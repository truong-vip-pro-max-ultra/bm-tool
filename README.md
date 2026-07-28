# BM Group Manager

Công cụ desktop (PySide6) để tạo hàng loạt **nhóm tài sản** trong Facebook Business
Manager, chia Fanpage vào các nhóm và quản lý / xoá nhóm.

## Cài đặt & chạy

```bash
pip install -r requirements.txt
python main.py
```

## Đóng gói bản .exe

```bash
pip install nuitka pillow
python build.py
```

Ra `build/BM-Tool/BM-Tool.exe` — copy nguyên **thư mục** đó đi máy khác là chạy,
không cần cài Python.

- **Không lộ mã nguồn**: Nuitka biên dịch Python sang C rồi build nhị phân, bản
  phát hành không kèm file `.py` nào (khác PyInstaller, vốn chỉ nén bytecode —
  giải nén ra là đọc lại được). `build.py` tự kiểm tra và báo lỗi nếu còn sót `.py`.
- **Ẩn console** qua `--windows-console-mode=disable`, **icon** lấy từ `app.ico`
  do `make_icon.py` sinh ra từ chính logo trong `icons.py` (6 cỡ, 16→256 px).
- Lần build đầu mất khoảng 5–15 phút; các lần sau nhanh hơn nhờ cache.
- `config.json` (chứa cookie) **không** đi kèm bản đóng gói — `build.py` xoá nếu
  thấy lọt vào. Khi chạy, app tạo `config.json` mới cạnh file `.exe`.

## Luồng sử dụng

1. **Dán cookie** vào ô trên cùng → bấm **Kết nối**. Cookie phải có `c_user` và `xs`.
2. Chọn **Business Manager**. App tự tải sẵn danh sách nhóm và page của BM đó.
3. Tab **Tạo nhóm & chia page**:
   - Nhập tên nhóm (mỗi dòng một tên) hoặc dùng **Sinh nhanh** (tiền tố + số lượng).
   - Chọn cách chia:
     - **Chia đều** — vd 200 page / 3 nhóm → 66, 66, 68 (phần lẻ dồn vào nhóm cuối).
     - **Số lượng** — mỗi nhóm N page; bật *Cho phép trùng page* để quay vòng khi hết
       page, các nhóm sẽ dùng chung page.
     - **Thủ công** — bảng để trống, nhấn đúp từng dòng để dán ID page (mỗi dòng một ID).
   - Bấm **Xem trước** để dựng bảng, sửa lại nếu cần, rồi **Bắt đầu tạo nhóm**.
     Xong sẽ tự chuyển sang tab Quản lý với danh sách đã cập nhật.
4. Tab **Quản lý nhóm**: tìm kiếm, tick chọn để **Chia page** bổ sung hoặc **Xoá nhóm**.
5. Tab **BM đối tác**: xem danh sách BM đối tác của BM gốc, chia page sang đối tác
   hoặc gỡ đối tác.
   - **Đối tác nhận** lấy từ một trong ba nguồn: các đối tác đang **tick** ở bảng,
     một **BM khác của chính cookie** (chọn trong danh sách), hoặc **nhập tay** ID
     (mỗi dòng một ID).
   - **Page đem chia**: toàn bộ page của BM gốc, hoặc tự dán danh sách ID page.
     Mỗi đối tác chỉ tốn **một** request duy nhất chứa trọn danh sách page —
     không chia lô, vì bắn nhiều request liên tiếp dễ bị Facebook khoá BM.
   - **Gỡ đối tác** xoá các đối tác đang tick khỏi BM gốc — đối tác mất toàn bộ
     quyền với tài sản đã được chia.
6. Tab **Cài đặt**: số luồng, delay ngẫu nhiên, số page mỗi request (**chỉ áp dụng
   cho nhóm tài sản**), số lần thử lại, thời gian chờ mạng, tông màu, ghi nhớ
   cookie. Lưu vào `config.json`.

Thiếu dữ liệu ở đâu thì app tự tải ở đó — bấm "Xem trước" hay "Chia page" khi chưa
có danh sách page sẽ tự tải rồi làm tiếp, không cần sang tab khác bấm nút.

## Cấu trúc mã nguồn

| File | Vai trò |
|------|---------|
| `app.py` | Lớp API thuần: token, liệt kê BM / nhóm / page / đối tác, tạo nhóm, thêm page, xoá nhóm, chia page cho đối tác, gỡ đối tác. Không phụ thuộc GUI. |
| `tasks.py` | Thuật toán chia page + worker chạy nền (đa luồng, delay, thử lại, huỷ giữa chừng). |
| `config.py` | Đọc / ghi `config.json`. |
| `theme.py` | Bảng màu và stylesheet, hai tông tối / sáng. |
| `icons.py` | Bộ icon SVG nội tuyến, tô màu theo tông giao diện. |
| `widgets.py` | Thành phần dùng lại: thẻ, chip trạng thái, segmented control, nhật ký, hộp thoại. |
| `pages.py` | Bốn trang chức năng. |
| `main.py` | Cửa sổ chính: trạng thái dùng chung, điều phối worker. |
| `build.py` | Đóng gói bản phát hành bằng Nuitka. |
| `make_icon.py` | Sinh `app.ico` từ logo trong `icons.py`. |

### Hai điểm kiến trúc đáng lưu ý

**Dữ liệu dùng chung.** Danh sách page, nhóm và đối tác chỉ tồn tại một bản duy nhất
trên `MainWindow`. Các trang lấy qua `ensure_pages()` / `ensure_groups()` /
`ensure_partners()` — các hàm này
tự tải nếu chưa có, gộp nhiều lời gọi trùng thành một lượt, rồi phát
`on_data_changed()` cho mọi trang. Nhờ vậy các tab luôn nhất quán và không có tab
nào giữ bản sao cũ.

**Hàng đợi worker.** `run_worker()` xếp hàng khi đang bận thay vì từ chối, nên các
thao tác nối nhau được (tạo nhóm xong → tự tải lại danh sách). Mỗi tín hiệu
(`finished_ok`, `failed`, `finished`) được gắn kèm đúng worker phát ra nó; nếu dùng
slot chung thì tín hiệu đến muộn của worker cũ sẽ xoá callback của worker mới.

## Xử lý sự cố

**"Facebook trả HTTP 4xx khi lấy token (request bị chặn, không phải do cookie)"**
Request tới `facebook.com` bị từ chối. Lưu ý: `get_info_token()` **cố ý không gửi
`user-agent`** — facebook.com trả HTTP 400 khi thấy UA trình duyệt mà thiếu bộ
header client-hints đi kèm. Đừng thêm UA vào đó (endpoint GraphQL thì ngược lại,
vẫn cần UA).

**"Cookie đã hết hạn, bị đăng xuất hoặc đang checkpoint"**
Đây mới là lỗi cookie thật — HTML trả về có `"ACCOUNT_ID":"0"`. Lấy lại cookie mới.

**Danh sách đối tác thiếu so với trên web**
Query đối tác (`DOC_IDS["list_partner"]`) không nhận biến cursor nên hiện chỉ lấy
**trang đầu** — BM nào nhiều đối tác hơn một trang sẽ bị thiếu phần sau. Muốn lấy
đủ phải capture lại request phân trang của tab Partners rồi bổ sung vòng lặp cursor
như `get_list_group_bm()` đang làm.

**Facebook đổi API** → các `doc_id` gom trong `DOC_IDS` ở đầu `app.py`, chỉ cần
cập nhật ở đó.

## Bảo mật

- Cookie lưu **dạng thường** trong `config.json`. Máy dùng chung nên tắt *Ghi nhớ
  cookie* trong tab Cài đặt.
- `config.json` và `app_backup.py` (có cookie hardcode) đã nằm trong `.gitignore` —
  **không commit hai file này**.
- Chạy quá nhanh dễ bị Facebook chặn tạm thời: nên để delay tối thiểu 1 giây và số
  luồng thấp (2–3).
