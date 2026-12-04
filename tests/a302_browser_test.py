"""Browser acceptance tests against an isolated A302 demo and feedback database."""
import runpy
import tempfile
import threading
import unittest
from pathlib import Path

import cv2
import numpy as np
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
create_demo = runpy.run_path(str(ROOT / 'tools/build-preview.py'))['create_demo']


class A302BrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        server = make_server('127.0.0.1', 0, None, threaded=True)
        cls.addClassCleanup(server.server_close)
        cls.base = f'http://127.0.0.1:{server.server_port}'
        server.app = create_demo(cls.base, Path(temporary.name) / 'qa.sqlite3')
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(worker.join, 3)
        cls.addClassCleanup(server.shutdown)
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(channel='chrome', headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 1250, 'height': 960}, device_scale_factor=2)
        self.addCleanup(self.context.close)
        self.errors = []
        self.page = self.new_page()
        self.page.goto(self.base)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def new_page(self):
        page = self.context.new_page()
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        return page

    def change_sample(self, **changes):
        self.page.evaluate('(changes) => { Object.assign(sample, changes); updateSample(); }', changes)

    def value(self, name):
        return self.page.locator(f'[data-value="{name}"]')

    def start_replay(self):
        self.page.locator('[data-history=toggle]').click()

    def test_qr_01_decode_submit_display_and_deduplicate(self):
        qr = self.page.locator('[data-feedback-qr]')
        expect(qr).to_be_visible()
        self.page.wait_for_function('document.querySelector("[data-feedback-qr]").naturalWidth > 0')
        pixels = cv2.imdecode(np.frombuffer(qr.screenshot(), dtype=np.uint8), cv2.IMREAD_COLOR)
        destination, _, _ = cv2.QRCodeDetector().detectAndDecode(pixels)
        self.assertEqual(destination, self.base + '/gop-y/')
        student = self.new_page()
        student.set_viewport_size({'width': 390, 'height': 760})
        student.goto(destination)
        student.locator('label.pin').nth(1).click()
        student.locator('.options label', has_text='Chói').click()
        student.get_by_role('button', name='Gửi phản hồi').click()
        expect(student.locator('#result')).to_have_text('Đã ghi nhận phản hồi.')
        student.get_by_role('button', name='Gửi phản hồi').click()
        expect(student.locator('#result')).to_contain_text('15 phút qua')
        expect(self.page.locator('[data-feedback-zone="2"] p')).to_contain_text('Chói 1', timeout=15_000)
        expect(self.page.locator('[data-zone-feedback="2"]')).to_have_text('1 góp ý')
        self.assertTrue(student.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_qr_02_form_validation_and_retry_after_network_error(self):
        student = self.new_page()
        student.goto(self.base + '/gop-y/')
        button = student.get_by_role('button', name='Gửi phản hồi')
        button.click()
        expect(student.locator('#result')).to_be_empty()
        student.locator('label.pin').nth(2).click()
        button.click()
        expect(student.locator('#result')).to_be_empty()
        student.locator('.options label', has_text='Nóng').click()
        student.route('**/api/feedback', lambda route: route.abort())
        button.click()
        expect(student.locator('#result')).to_contain_text('Vui lòng thử lại')
        expect(button).to_be_enabled()
        student.unroute('**/api/feedback')
        button.click()
        expect(student.locator('#result')).to_have_text('Đã ghi nhận phản hồi.')

    def test_qr_06_dashboard_recovers_after_feedback_service_returns(self):
        page = self.new_page()
        page.route('**/api/summary', lambda route: route.fulfill(status=503, body='unavailable'))
        page.goto(self.base)
        status = page.locator('[data-value=feedback_status]')
        expect(status).to_contain_text('Chưa tải được')
        page.unroute('**/api/summary')
        expect(status).to_be_empty(timeout=15_000)
        expect(page.locator('[data-feedback-zone="1"] p')).to_contain_text('Thiếu sáng')

    def test_ai_10_dashboard_reports_warning_warmup_unstable_and_offline(self):
        forecast = self.value('forecast')
        expect(forecast).to_contain_text('28 °C')
        expect(forecast).to_contain_text('sau 15 phút: 28.1 °C')
        expect(self.page.locator('.cl-forecast')).to_have_class('cl-forecast is-warning')
        self.change_sample(heat_forecast={'status': 'collecting', 'samples': 9})
        expect(forecast).to_contain_text('9/10')
        expect(self.page.locator('.cl-forecast')).to_have_class('cl-forecast')
        self.change_sample(heat_forecast={'status': 'unstable'})
        expect(forecast).to_contain_text('biến động mạnh')
        self.change_sample(online=False)
        expect(forecast).to_contain_text('ngoại tuyến')

    def test_ai_11_incomplete_forecast_hides_missing_fields(self):
        self.change_sample(heat_forecast={'status': 'ready', 'at10': 27.6, 'at15': 28.1})
        expect(self.value('forecast')).to_have_text('Sau 10 phút: 27.6 °C · sau 15 phút: 28.1 °C.')
        self.change_sample(heat_forecast={'status': 'ready', 'at10': 27.6})
        expect(self.value('forecast')).not_to_contain_text('undefined')
        expect(self.page.locator('.cl-forecast')).to_have_class('cl-forecast')

    def test_co_01_source_and_numeric_value(self):
        expect(self.value('co2_ppm')).to_have_text('856')
        expect(self.value('co2_note')).to_have_text('Wokwi · mô phỏng')
        self.change_sample(co2_source='SCD41', co2_ppm='1234', co2_valid='true')
        expect(self.value('co2_ppm')).to_have_text('1234')
        expect(self.value('co2_note')).to_have_text('SCD41 · cảm biến')

    def test_co_02_invalid_recovery_and_last_reading_offline(self):
        self.change_sample(co2_source='SCD41', co2_valid=False)
        expect(self.value('co2_ppm')).to_have_text('—')
        expect(self.value('co2_note')).to_contain_text('chờ số đo')
        self.change_sample(co2_ppm='NaN', co2_valid=True)
        expect(self.value('co2_ppm')).to_have_text('—')
        self.change_sample(co2_ppm=950, co2_valid=True)
        expect(self.value('co2_ppm')).to_have_text('950')
        self.change_sample(online=False)
        expect(self.value('co2_ppm')).to_have_text('950')
        expect(self.value('co2_note')).to_contain_text('số đo cuối')

    def test_ls_01_snapshots_control_lock_and_return_to_live(self):
        self.start_replay()
        expect(self.value('history_people')).to_have_text('3')
        expect(self.value('history_alarms')).to_have_text('Dự báo sắp nóng')
        expect(self.value('history_fan')).to_have_text('Thủ công · bật')
        expect(self.page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '2,3')
        self.page.locator('[data-history=range]').fill('1800')
        expect(self.value('history_people')).to_have_text('12')
        expect(self.value('history_fan')).to_have_text('Tự động · bật')
        expect(self.value('history_alarms')).to_have_text('Không có')
        expect(self.page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '1,2')
        expect(self.page.locator('.cl-pin[data-light="1"]')).to_be_disabled()
        expect(self.page.locator('[data-fan]')).to_be_disabled()
        expect(self.page.locator('[data-counter=reset]')).to_be_disabled()
        self.start_replay()
        expect(self.page.locator('[data-history=panel]')).to_be_hidden()
        expect(self.page.locator('[data-fan]')).to_be_enabled()
        expect(self.page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '2,3')

    def test_ls_02_date_without_data_and_future_date_are_explicit(self):
        self.start_replay()
        date = self.page.locator('[data-history=date]')
        date.fill('2000-01-01T12:00')
        expect(self.value('history_status')).to_contain_text('Chưa có dữ liệu')
        expect(self.value('history_people')).to_have_text('—')
        expect(self.value('history_alarms')).to_have_text('—')
        date.fill('2099-01-01T12:00')
        expect(self.value('history_status')).to_have_text('Chọn thời điểm trong quá khứ.')

    def test_ls_03_history_server_error_and_retry(self):
        self.page.evaluate("""() => {
            window.originalGet = previewHttp.get;
            previewHttp.get = () => ({
                subscribe(ok, error) {
                    error();
                    return {unsubscribe() {}};
                }
            });
        }
        """)
        self.start_replay()
        expect(self.value('history_status')).to_contain_text('Tải lịch sử lỗi')
        expect(self.value('history_people')).to_have_text('—')
        self.page.evaluate('() => { previewHttp.get = originalGet; }')
        self.page.locator('[data-history=range]').fill('1800')
        expect(self.value('history_people')).to_have_text('12')

    def test_ls_04_late_old_history_response_cannot_overwrite_newer_selection(self):
        self.page.evaluate("""() => {
            window.qaIssued = window.qaFinished = 0;
            previewHttp.get = (url) => ({
                subscribe(ok) {
                    const i = ++qaIssued;
                    const query = new URLSearchParams(url.split('?')[1]);
                    const ts = Number(query.get('endTs')) - 1;
                    setTimeout(() => {
                        ok({occupancy: [{ts, value: i === 1 ? '99' : '12'}]});
                        qaFinished++;
                    }, i === 1 ? 1000 : 20);
                    return {unsubscribe() {}};
                }
            });
        }
        """)
        self.start_replay()
        self.page.wait_for_function('qaIssued === 1')
        self.page.locator('[data-history=range]').fill('1800')
        expect(self.value('history_people')).to_have_text('12')
        self.page.wait_for_function('qaFinished === 2')
        expect(self.value('history_people')).to_have_text('12')

    def test_rg_01_independent_light_controls_and_fan_mode(self):
        scene = self.page.locator('.cl-lit-scene')
        self.page.locator('.cl-light-control[data-light="1"]').click()
        expect(scene).to_have_attribute('data-active-lights', '1,2,3')
        self.page.locator('.cl-light-control[data-light="4"]').click()
        expect(scene).to_have_attribute('data-active-lights', '1,2,3,4')
        self.page.locator('[data-mode=AUTO]').click()
        expect(self.page.locator('[data-mode=AUTO]')).to_have_class('is-selected')
        self.page.locator('[data-fan]').click()
        expect(self.page.locator('[data-fan]')).to_have_text('Bật quạt')
        expect(self.page.locator('[data-mode=MANUAL]')).to_have_class('is-selected')

    def test_rg_02_rpc_timeout_keeps_illumination_and_reenables_control(self):
        self.page.evaluate("""() => {
            window.originalPost = previewHttp.post;
            previewHttp.post = function(url, body) {
                if (!url.startsWith('/api/rpc/')) return originalPost(url, body);
                return {subscribe(ok, error) { error(); return {unsubscribe() {}}; }};
            };
        }
        """)
        control = self.page.locator('.cl-light-control[data-light="1"]')
        control.click()
        expect(self.page.locator('.cl-message')).to_contain_text('Không nhận được phản hồi')
        expect(self.page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '2,3')
        expect(control).to_be_enabled()
        self.page.evaluate('() => { previewHttp.post = originalPost; }')
        control.click()
        expect(self.page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '1,2,3')


if __name__ == '__main__':
    unittest.main()
