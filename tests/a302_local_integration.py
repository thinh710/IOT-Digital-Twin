"""End-to-end checks on a disposable local ThingsBoard, with a simulated MQTT device."""
import argparse
import base64
import json
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import paho.mqtt.client as mqtt
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'thingsboard'))
from api import Client, eid, env_file, uid

TELEMETRY_TOPIC = 'v1/devices/me/telemetry'
LIGHTS = [f'light{i}_state' for i in range(1, 5)]


def present(client, kind, entity, keys, **query):
    response = client.get(f'/api/plugins/telemetry/{kind}/{entity}/values/timeseries',
                          {'keys': ','.join(keys), **query})
    return {key: series[0]['value'] for key, series in response.items()
            if series and series[0]['value'] is not None}


def until(check, description, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.2)
    raise AssertionError(description)


def authorization_storage(auth):
    storage = {}
    for source, target in [('token', 'jwt_token'), ('refreshToken', 'refresh_token')]:
        jwt = auth[source]
        encoded = jwt.split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4)))
        storage[target] = jwt
        storage[target + '_expiration'] = str(claims['exp'] * 1000)
    return storage


def provision_scenario(client, runtime):
    suffix = uuid.uuid4().hex[:10]
    template_device = client.get('/api/device/' + runtime['TB_DEVICE_ID'])
    template_asset = client.get('/api/asset/' + runtime['TB_ASSET_ID'])
    device = uid(client.post('/api/device', {'name': 'A302 QA ESP32 ' + suffix,
                 'type': template_device['type'], 'deviceProfileId': template_device['deviceProfileId']}))
    asset = uid(client.post('/api/asset', {'name': 'A302 QA room ' + suffix,
                'type': template_asset['type'], 'assetProfileId': template_asset['assetProfileId']}))
    client.post('/api/v2/relation', {'from': eid('ASSET', asset), 'to': eid('DEVICE', device),
                                    'type': 'Contains', 'typeGroup': 'COMMON'})
    client.post(f'/api/plugins/telemetry/DEVICE/{device}/attributes/SERVER_SCOPE', {'inactivityTimeout': 20000})
    configuration = client.get('/api/dashboard/' + runtime['TB_DASHBOARD_ID'])['configuration']
    for alias in configuration['entityAliases'].values():
        ref = alias['filter']['singleEntity']
        ref['id'] = device if ref['entityType'] == 'DEVICE' else asset
    for widget in configuration['widgets'].values():
        if widget['type'] == 'latest':
            widget['config']['settings']['deviceId'] = device
    dashboard = uid(client.post('/api/dashboard', {'title': 'A302 local QA ' + suffix, 'configuration': configuration}))
    return device, asset, dashboard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env', type=Path, required=True)
    parser.add_argument('--runtime-env', type=Path, required=True)
    parser.add_argument('--mqtt-port', type=int, default=11883)
    args = parser.parse_args()
    config, runtime = env_file(args.env), env_file(args.runtime_env)
    base, feedback_base = runtime['TB_BASE_URL'], config['FEEDBACK_PUBLIC_URL']
    if any(urlsplit(url).hostname not in ('127.0.0.1', 'localhost') for url in (base, feedback_base)):
        parser.error('Use a disposable ThingsBoard and feedback service on loopback.')
    client = Client(base)
    auth = client.post('/api/auth/login', {'username': config['TB_USERNAME'], 'password': config['TB_PASSWORD']})
    client.auth = 'Bearer ' + auth['token']
    device, asset, dashboard = provision_scenario(client, runtime)

    broker = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='a302-local-qa-' + uuid.uuid4().hex)
    broker.username_pw_set(client.get(f'/api/device/{device}/credentials')['credentialsId'])
    ready, stopped = threading.Event(), threading.Event()
    lock = threading.Lock()
    state = {'sensor_valid': True, 'humidity': 60, 'rssi': -55, 'co2_valid': True,
             'co2_source': 'WOKWI_SIM', 'co2_ppm': 856, 'counter_state': 'IDLE', 'fan_state': True}

    def publish(timestamp=None):
        with lock:
            data = dict(state)
        payload = {'ts': timestamp, 'values': data} if timestamp is not None else data
        return broker.publish(TELEMETRY_TOPIC, json.dumps(payload), qos=1)

    def on_connect(client, userdata, flags, reason, properties):
        if not reason.is_failure:
            client.subscribe('v1/devices/me/rpc/request/+', qos=1)

    def on_message(client, userdata, message):
        request = json.loads(message.payload)
        method, params = request['method'], request['params']
        with lock:
            if method in ('setLight1', 'setLight2', 'setLight3', 'setLight4'):
                state[f'light{method[-1]}_state'] = params
            if method == 'setFanMode':
                state['fan_mode'] = params
        client.publish(message.topic.replace('/request/', '/response/'), json.dumps({'success': True, 'value': params}), qos=1)
        publish()

    def keep_active():
        while not stopped.wait(3):
            publish()

    broker.on_connect = on_connect
    broker.on_subscribe = lambda *args: ready.set()
    broker.on_message = on_message
    broker.connect('127.0.0.1', args.mqtt_port, 30)
    broker.loop_start()
    worker = threading.Thread(target=keep_active, daemon=True)

    try:
        assert ready.wait(10), 'MQTT subscription not confirmed'
        last_timestamp = int(time.time() * 1000) - 500
        first_timestamp = last_timestamp - 14 * 60000
        for i in range(15):
            before = i < 7
            timestamp = first_timestamp + i * 60000
            state.update(temperature=25.1 + i * 0.1, occupancy=12 if before else 3,
                         fan_mode='AUTO' if before else 'MANUAL', light1_state=before,
                         light2_state=True, light3_state=not before, light4_state=False)
            publish(timestamp).wait_for_publish(5)
            until(lambda: int(present(client, 'DEVICE', device, ['last_seen']).get('last_seen', 0)) == timestamp,
                  f'Rule Chain did not persist MQTT sample {i + 1}')
        worker.start()
        prediction = present(client, 'DEVICE', device, ['heat_forecast', 'anomaly_type', 'co2_ppm'])
        assert json.loads(prediction['heat_forecast'])['minutes'] == 15, prediction
        assert prediction['anomaly_type'] == 'HEAT_FORECAST' and prediction['co2_ppm'] == '856', prediction
        until(lambda: present(client, 'ASSET', asset, ['anomaly_type']).get('anomaly_type') == 'HEAT_FORECAST',
              'Asset missing HEAT_FORECAST')
        print('TB01 PASS: real MQTT / Rule Engine, 15-minute boundary and CO2 telemetry', flush=True)
        archived = present(client, 'DEVICE', device, ['occupancy', 'fan_mode', *LIGHTS],
                           startTs=0, endTs=first_timestamp + 5 * 60000 + 1, limit=1, agg='NONE', orderBy='DESC')
        assert archived['occupancy'] == '12' and archived['fan_mode'] == 'AUTO', archived
        assert archived['light1_state'] == 'true' and archived['light3_state'] == 'false', archived
        print('TB02 PASS: real historical API returns as-of sample for zero startTs and DESC limit one', flush=True)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel='chrome', headless=True)
            context = browser.new_context(viewport={'width': 1450, 'height': 1150}, timezone_id='Asia/Ho_Chi_Minh')
            storage = json.dumps(authorization_storage(auth))
            authenticated_origin = json.dumps(base)
            context.add_init_script(f'if(location.origin==={authenticated_origin}) for(const[k,v]of Object.entries({storage}))localStorage.setItem(k,v);')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base + '/dashboards/' + dashboard, wait_until='domcontentloaded')
            expect(page.locator('.cl-twin')).to_be_visible(timeout=60_000)
            expect(page.locator('[data-value=co2_ppm]')).to_have_text('856', timeout=20_000)
            expect(page.locator('[data-value=forecast]')).to_contain_text('28 °C')
            page.locator('[data-history=toggle]').click()
            expect(page.locator('[data-value=history_alarms]')).to_contain_text('Dự báo sắp nóng')
            age = int(time.time() * 1000) - (first_timestamp + 4 * 60000)
            page.locator('[data-history=range]').fill(str(3600 - round(age / 15000) * 15))
            expect(page.locator('[data-value=history_people]')).to_have_text('12')
            expect(page.locator('[data-value=history_fan]')).to_have_text('Tự động · bật')
            expect(page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '1,2')
            expect(page.locator('[data-fan]')).to_be_disabled()
            page.locator('[data-history=toggle]').click()
            expect(page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '2,3')
            page.locator('.cl-light-control[data-light="1"]').click()
            expect(page.locator('.cl-lit-scene')).to_have_attribute('data-active-lights', '1,2,3')
            print('TB03 PASS: authenticated live dashboard, replay and two-way MQTT RPC', flush=True)

            expect(page.locator('[data-feedback-zone="4"] p')).to_contain_text('Nóng')
            student = context.new_page()
            student.goto(feedback_base + '/')
            count = student.request.get(feedback_base + '/api/summary').json()['zones']['4']['heat']
            student.locator('label.pin').nth(3).click()
            student.locator('.options label', has_text='Nóng').click()
            student.get_by_role('button', name='Gửi phản hồi').click()
            expect(student.locator('#result')).to_contain_text('Đã ghi nhận')
            expect(page.locator('[data-feedback-zone="4"] p')).to_contain_text(f'Nóng {count + 1}', timeout=15_000)
            print('TB04 PASS: unauthenticated feedback container and dashboard CORS', flush=True)

            stopped.set()
            worker.join(5)
            broker.disconnect()
            until(lambda: present(client, 'DEVICE', device, ['anomaly_type']).get('anomaly_type') == 'CONNECTION_LOST',
                  'ThingsBoard did not record CONNECTION_LOST', timeout=45)
            expect(page.locator('[data-value=forecast]')).to_contain_text('ngoại tuyến')
            expect(page.locator('[data-fan]')).to_be_disabled()
            assert not errors, errors
            print('TB05 PASS: broker disconnect, real OFFLINE rule and disabled controls', flush=True)
            browser.close()
    finally:
        stopped.set()
        if worker.ident is not None:
            worker.join(5)
        broker.disconnect()
        broker.loop_stop()


if __name__ == '__main__':
    main()
