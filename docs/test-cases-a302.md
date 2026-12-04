# Test case và kết quả kiểm thử lại A302

Ngày kiểm thử 04/12/2026. Phạm vi gồm bốn tính năng mới và hồi quy chức năng đèn, quạt, đếm người, cảnh báo và bố cục dashboard.

Môi trường thử gồm Chrome, Node.js, Python, PlatformIO và ThingsBoard CE 4.3.1.5 cục bộ trong Docker. Các ca tích hợp dùng thiết bị MQTT mô phỏng và cơ sở dữ liệu kiểm thử riêng.

## Kết quả kiểm thử lại

**39/39 case đã chạy đạt ở lần kiểm thử cuối.** Bảng dưới tính theo mã ca. Một số ca có nhiều phép kiểm tra tự động, chẳng hạn CO03 có ba bài kiểm tra sơ đồ.

| Nhóm | Phạm vi | Đạt |
|---|---|---:|
| Phản hồi chỗ ngồi | QR01–QR07 | 7/7 |
| Cảnh báo nóng sớm | AI01–AI11 | 11/11 |
| CO₂ và firmware | CO01–CO06 | 6/6 |
| Xem lại lịch sử | LS01–LS04 | 4/4 |
| Hồi quy chức năng hiện có | RG01–RG06 | 6/6 |
| Tích hợp ThingsBoard cục bộ | TB01–TB05 | 5/5 |

### Lỗi phát hiện và đã sửa

| Mã | Kết quả ở lần thử đầu | Kết quả sau khi sửa |
|---|---|---|
| BUG-01 | AI02, AI03 và AI05 sai ở mốc làm tròn hoặc cảnh báo khi số đo đã chạm ngưỡng. Ca chạm ngưỡng đúng phút 15 bị bỏ sót. | Tính đúng mốc 14 và 15 phút, loại mốc sau 15 phút và kết thúc cảnh báo sớm khi số đo đã chạm ngưỡng. |
| BUG-02 | AI11 hiển thị `undefined` trong cảnh báo khi gói dự báo thiếu trường. | Dashboard chỉ hiện những dữ liệu dự báo đủ trường, kiểm tra kiểu số trước khi cảnh báo. |
| BUG-03 | TB01 dừng tại Rule Engine vì môi trường Nashorn của ThingsBoard từ chối vòng lặp thiếu dấu ngoặc khối. | Bootstrap lại ThingsBoard bằng script đã sửa. Cả TB01–TB05 đều đạt qua MQTT, REST và dashboard thật trên máy. |

### Ca cần điều kiện riêng

| Mã | Điều kiện và bước thử | Trạng thái |
|---|---|---|
| WK01 | Chạy bản ESP32 đã build trong Wokwi, thay đổi núm CO₂ và đối chiếu telemetry. | Đã thử khởi động. VS Code báo giấy phép Wokwi đã hết hạn. |
| HW01 | Đấu SCD41 vật lý, xác minh số đo và thử tháo rồi nối lại cảm biến. | Chưa chạy trên phần cứng thật. Hành vi lỗi và thử lại đã qua CO05 với cảm biến giả lập trong test C++. |
| AWS01 | Chạy checklist tích hợp và kiểm tra truy cập từ thiết bị sử dụng thực tế trên AWS. | Chưa chạy trên AWS. TB01–TB05 đã chạy trên ThingsBoard cục bộ. |

## Phản hồi QR và bản đồ chỗ ngồi

| Mã | Dữ liệu và bước kiểm thử | Kết quả mong đợi |
|---|---|---|
| QR01 | Giải mã QR. Mở trang ở chiều rộng 390 px, chọn vùng 2 và Chói, gửi hai lần. | QR mở đúng URL. Dashboard tăng đúng một lượt ở vùng 2 trên thẻ tổng hợp và sơ đồ. Trang vừa màn hình. |
| QR02 | Gửi khi thiếu vùng hoặc loại phản hồi. Sau đó chọn đủ, giả lập lỗi mạng và thử lại. | Biểu mẫu chặn gửi thiếu. Lỗi mạng có thông báo, cho phép gửi lại và ghi đúng một lượt. |
| QR03 | Gửi 12 tổ hợp vùng và loại. Thử thêm vùng 0, 5, chuỗi, số lẻ, boolean, dữ liệu thiếu, JSON lỗi và dữ liệu quá lớn. | Tổ hợp hợp lệ được lưu. Dữ liệu sai trả HTTP 400, dữ liệu quá lớn trả HTTP 413. |
| QR04 | Gửi sáu yêu cầu đồng thời từ cùng phiên trình duyệt, cùng vùng và loại. | Chỉ một yêu cầu tạo lượt góp ý. |
| QR05 | Kiểm tra một lượt ở giây 899 và 900, rồi gửi lại. | Lượt còn xuất hiện ở giây 899, hết hạn ở giây 900 và có thể gửi lại. |
| QR06 | Làm API tổng hợp trả HTTP 503, sau đó khôi phục. | Dashboard hiện lỗi và tự cập nhật khi dịch vụ trở lại. |
| QR07 | Gửi bằng hai phiên riêng, mở lại cơ sở dữ liệu và truy cập từ hai origin. | Hai lượt được giữ. API chỉ trả số tổng hợp và gửi header CORS cho origin dashboard đã cấu hình. |

## Cảnh báo nóng sớm

| Mã | Dữ liệu và bước kiểm thử | Kết quả mong đợi |
|---|---|---|
| AI01 | Lần lượt cung cấp 9 và 10 mẫu nhiệt độ theo phút. | Mẫu thứ 9 còn thu thập. Mẫu thứ 10 tạo dự báo. |
| AI02 | Tăng đều từ 25,2 °C đến 26,6 °C qua 15 mẫu. | Dự báo 27,6 °C sau 10 phút, 28,1 °C sau 15 phút và chạm ngưỡng sau 14 phút. |
| AI03 | Dùng xu hướng chạm đúng 28 °C ở phút thứ 15. | Phát cảnh báo `HEAT_FORECAST` với thời gian 15 phút. |
| AI04 | Dùng xu hướng chạm ngưỡng ngay sau phút thứ 15, dù số hiển thị được làm tròn thành 28 °C. | Không phát cảnh báo sớm. |
| AI05 | Đưa số đo đến đúng 28 °C, rồi tăng lên 28,1 °C. | Cảnh báo dự báo kết thúc tại ngưỡng. Khi vượt ngưỡng, rule phát `HIGH_TEMPERATURE`. |
| AI06 | Cấp chuỗi ổn định, giảm dần và dao động mạnh. | Không phát cảnh báo sớm. Chuỗi dao động mạnh có trạng thái chờ ổn định. |
| AI07 | Gửi hai mẫu cùng phút và thêm mẫu ở phút sau. | Mẫu mới thay mẫu cùng phút. Cửa sổ chỉ giữ 15 mẫu. |
| AI08 | Bỏ một phút, gửi mẫu cảm biến lỗi hoặc phát sự kiện ngoại tuyến. | Mô hình đặt lại cửa sổ và chờ đủ mẫu mới. |
| AI09 | Đổi ngưỡng ThingsBoard từ 28 °C thành 29 °C. | Áp dụng ngưỡng mới khi đánh giá dự báo. |
| AI10 | Đưa dashboard qua trạng thái cảnh báo, thu thập, dao động mạnh và ngoại tuyến. | Nội dung và màu cảnh báo đổi đúng, dự báo tạm dừng khi ngoại tuyến. |
| AI11 | Gửi dữ liệu dự báo thiếu số phút cảnh báo hoặc thiếu một mốc dự báo. | Chỉ hiển thị kết quả đầy đủ và hợp lệ. Không hiện `undefined` hay cảnh báo giả. |

## Đo và hiển thị CO₂

| Mã | Dữ liệu và bước kiểm thử | Kết quả mong đợi |
|---|---|---|
| CO01 | Cấp 856 ppm từ Wokwi và 1.234 ppm từ SCD41. | Dashboard hiện đúng số và phân biệt nguồn. |
| CO02 | Gửi số đo lỗi, khôi phục rồi đưa thiết bị ngoại tuyến. | Hiện dấu gạch khi số đo lỗi, cập nhật khi hồi phục và ghi rõ số đo cuối khi ngoại tuyến. |
| CO03 | Chạy kiểm tra sơ đồ Wokwi và chân firmware. | GPIO34 nhận tín hiệu núm xoay. Nguồn, GND, đèn và các tia A/B khớp sơ đồ. |
| CO04 | Cấp ADC 0, 2.048 và 4.095 cho nhánh mô phỏng firmware. | Đầu ra lần lượt là 400, 1.400 và 2.400 ppm. |
| CO05 | Mô phỏng SCD41 đang khởi động, số đo cũ, lỗi I²C, thử lại và số đọc bằng 0. | Số đo hết hạn sau 15 giây. Firmware chờ trước khi thử lại và loại số đo lỗi. |
| CO06 | Clean build hai môi trường `esp32dev` và `esp32dev-hardware`. | Sinh được firmware cho cả hai môi trường. |

## Xem lại lịch sử

| Mã | Dữ liệu và bước kiểm thử | Kết quả mong đợi |
|---|---|---|
| LS01 | Xem mốc mới nhất, kéo về mốc cũ rồi quay lại trực tiếp. | Số người, đèn, quạt và cảnh báo đúng với từng mốc. Điều khiển bị khóa khi xem lại. |
| LS02 | Chọn mốc trước khi có dữ liệu và một mốc tương lai. | Hiện trạng thái trống hoặc thông báo chọn mốc quá khứ. |
| LS03 | Giả lập API lịch sử lỗi rồi chọn lại mốc. | Dashboard báo lỗi tải và lấy lại được dữ liệu ở lần thử tiếp theo. |
| LS04 | Chọn mốc khác khi phản hồi cho mốc trước vẫn chờ. | Phản hồi đến trễ không ghi đè mốc mới. |

## Hồi quy chức năng hiện có

| Mã | Dữ liệu và bước kiểm thử | Kết quả mong đợi |
|---|---|---|
| RG01 | Bật từng dải, chuyển quạt sang AUTO rồi bấm điều khiển quạt. | Đúng dải sáng thay đổi. Điều khiển trực tiếp chuyển quạt sang MANUAL. |
| RG02 | Giả lập lệnh RPC quá hạn, sau đó gửi lại. | Dashboard báo quá hạn, giữ trạng thái từ telemetry, mở khóa nút và nhận lệnh mới. |
| RG03 | Chạy bộ rule có sẵn với nhiệt độ bất thường, Wi-Fi yếu, lệch lệnh và phục hồi. | Ngưỡng cảnh báo, trạng thái và xử lý lệnh cho kết quả mong đợi. |
| RG04 | Kiểm tra hình học dải sáng và mặt nạ khi bật cả bốn dải. | Dải 1 phủ bảng. Bốn dải phủ kín ảnh. |
| RG05 | Kiểm tra số người thiếu dữ liệu, bằng 0, cập nhật, ngoại tuyến và ở nhiều độ rộng màn hình. | Hiện đúng số, khóa hiệu chuẩn đúng điều kiện và bố cục vừa màn hình. |
| RG06 | Kiểm tra bộ đếm với vào, ra, quay đầu, rung nút, quá hạn và tràn millis. | Số đếm thay đổi đúng và không âm. |

## Tích hợp ThingsBoard cục bộ

| Mã | Dữ liệu và bước kiểm thử | Kết quả mong đợi |
|---|---|---|
| TB01 | Gửi 15 mẫu có timestamp và CO₂ qua MQTT. | Rule Engine lưu CO₂ và cảnh báo tại mốc 15 phút trên Device, rồi đồng bộ cảnh báo vào Asset. |
| TB02 | Gọi REST lịch sử ở một mốc giữa chuỗi, theo thứ tự giảm dần và lấy một điểm mỗi khóa. | Trả về mẫu mới nhất tại hoặc trước mốc cho số người, quạt và đèn. |
| TB03 | Mở dashboard ThingsBoard, xem lại rồi bấm điều khiển đèn trực tiếp. | Dashboard hiển thị đúng lịch sử, khóa nút khi xem lại và cập nhật dải đèn khi nhận phản hồi RPC. |
| TB04 | Gửi góp ý từ dịch vụ phản hồi có origin riêng. | Dashboard ThingsBoard đọc được lượt cập nhật qua CORS. |
| TB05 | Ngắt kết nối thiết bị MQTT QA. | ThingsBoard ghi `CONNECTION_LOST`, dashboard tạm dừng dự báo và khóa điều khiển. |

## Chạy lại bộ kiểm thử

Cài Chrome, Node.js, Python và các gói hỗ trợ. Bộ kiểm thử trình duyệt tự mở server trên một cổng rảnh và dùng SQLite tạm.

```powershell
python -m pip install -r feedback/requirements.txt playwright opencv-python paho-mqtt
npm install --no-save playwright
python -m unittest discover -s tests -p '*_test.py' -v
node --test tests/heat-forecast.test.cjs tests/rules.test.cjs tests/lighting.test.cjs tests/occupancy-panel.test.cjs
```

Các phép thử C++ dùng compiler hỗ trợ C++11.

```bash
g++ -std=c++11 -I tests/fixtures/co2 -DCLASSROOM_CO2_SIM tests/carbon-dioxide.test.cpp -o /tmp/co2-wokwi
/tmp/co2-wokwi
g++ -std=c++11 -I tests/fixtures/co2 tests/carbon-dioxide.test.cpp -o /tmp/co2-scd41
/tmp/co2-scd41
g++ -std=c++11 tests/people-counter.test.cpp -o /tmp/people-counter
/tmp/people-counter
```

Các case TB01–TB05 cần ThingsBoard thử nghiệm đã bootstrap và dịch vụ góp ý trên loopback. Script tạo thiết bị, asset và dashboard riêng cho mỗi lượt chạy.

```powershell
python tests/a302_local_integration.py --env <qa.env> --runtime-env <runtime/.env.local> --mqtt-port <mqtt-port>
```
