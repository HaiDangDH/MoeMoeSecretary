# Moe Moe Secretary — bản Python (chỉ Azur Lane, giao diện Tiếng Việt)

Linh vật màn hình (desktop mascot) viết lại từ đầu bằng **Python 3.11+ / PySide6**, chỉ giữ
adapter **Azur Lane** (dữ liệu từ <https://azurlane.koumakan.jp>). Đóng gói được thành một file
`MoeMoeSecretary.exe` chạy độc lập trên Windows, không hiện cửa sổ CMD.

## Cách dùng nhanh

1. Chạy `build_exe.bat` (nhấp đúp) → ra `dist\MoeMoeSecretary.exe`.
2. Chép `MoeMoeSecretary.exe` đi đâu tuỳ ý rồi nhấp đúp. Lần đầu chạy, chương trình tự tạo
   `config.yaml` và thư mục `cache\` **ngay cạnh file .exe**, rồi tải nhân vật *Nagato*.
3. Muốn đổi nhân vật: chuột phải vào nhân vật (hoặc icon khay hệ thống) → **Chọn nhân vật...**
4. Cập nhật lên bản mới mà không phải xoá dự án: kéo file `.zip` bản mới lên `update_and_build.bat`
   (xem mục [Cập nhật nhanh](#cập-nhật-nhanh-update_and_buildbat)).

Chạy trực tiếp từ mã nguồn (không cần build):

```bat
py -3.12 -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Điều khiển

| Thao tác | Tác dụng |
|---|---|
| Giữ chuột trái + kéo | Di chuyển nhân vật |
| Click chuột trái **1 lần** | Câu thoại ngẫu nhiên theo ngữ cảnh (kèm giọng nói nếu âm lượng > 0) |
| Click chuột trái **2 / 3 / 4 lần** liên tiếp | `Details` / `Secretary (Touch)` / `Secretary (Special Touch)` |
| Click chuột trái **5 lần** liên tiếp | Thoại **Affinity** theo điểm tương tác: Stranger (0–49), Friendly (50–99), Like (100–149), Love (từ 150); **Oath Skin luôn nói Love** |
| Nhấn giữ chuột trái **> 1,5 giây** (không kéo) | Thoại **Pledge** của trang phục **mặc định** (bất kể đang mặc bộ nào); nhả chuột không tính là một cú click |
| Click vào **hộp quà** trên đầu nhân vật | Mở quà: thoại `Present` (xem mục *Điểm tương tác*) |
| Nhấn giữ + **kéo Nhẫn Tuyên Thệ** thả vào nhân vật | Nghi thức trao nhẫn (xem mục *Nhẫn Tuyên Thệ*); thả ra ngoài thì nhẫn tự bay về |
| Click chuột phải | Menu nhanh (7 mục, xem bên dưới); mọi tuỳ chọn khác nằm trong **Cài đặt** |
| Nhấp chuột giữa / `Esc` / `Alt+F4` | Thoát gọn gàng |
| `J` / `K` | Trang phục tiếp theo / trước |
| `T` | Bật/tắt luôn hiển thị trên cùng |
| `S` | Lật ngang nhân vật |
| `F` | Bật/tắt hiệu ứng lơ lửng |

Phím tắt chỉ hoạt động khi cửa sổ nhân vật đang được chọn — **nhấp vào nhân vật một lần để lấy tiêu điểm**.
(Nếu dùng bộ gõ như Unikey và phím không ăn, chuyển sang chế độ tiếng Anh/`E` khi đang chọn nhân vật.)

Vùng nền trong suốt của cửa sổ cho chuột xuyên qua; chỉ phần thân nhân vật mới bắt chuột.

### Thoại điều khiển

Các thoại này dùng chung một hàm `Controller.play_voice_category(tên_mục, fallback_to_default, force_default)`:
tìm mục thoại theo tên (không phân biệt hoa/thường, chấp nhận biến thể như `Starting Mission` ~ `Mission Start`)
trong **trang phục đang mặc**; thiếu mục đó (hoặc mục đó không có file âm thanh) thì lấy của **trang phục mặc
định**; `force_default=True` thì luôn lấy của trang phục mặc định.

| Sự kiện | Mục thoại |
|---|---|
| Bật Hover Mode / bắt đầu Focus Mode | `Start mission` / `Starting mission` |
| Tắt Hover Mode / Focus Mode hết giờ | `Return from mission` |
| Click 2 / 3 / 4 lần | `Details` / `Secretary (Touch)` / `Secretary (Special Touch)` |
| Click 5 lần | `Affinity (Stranger / Friendly / Like / Love)` theo điểm |
| Nhấn giữ chuột trái > 1,5 giây | `Pledge` (luôn của trang phục mặc định) |
| Mở hộp quà | `Present` (thiếu thì dự phòng `Affinity (Love)`) |
| Không tương tác trong `idle_voice_interval` giây | Luân phiên `Task` → `Mail` → `Commission` → `Task`... (về `Task` khi đổi nhân vật) |

- **Đếm số lần click**: mỗi lần click chờ thêm **350 ms**; có click tiếp thì cộng dồn, hết hạn thì chốt thành cú click
  1–4 lần; đủ 5 lần thì chốt **ngay** (nên click đơn có độ trễ nhỏ ~0,35 s). Lần click thứ hai của một cú nhấp đúp
  (`mouseDoubleClickEvent`) được chuyển về cùng luồng xử lý với lần nhấn thường, nên không bị mất nhịp.
- Mỗi **cú** click liên tiếp (1–5 lần) hoặc lần nhấn giữ Pledge hợp lệ chỉ cộng **+1 điểm** (không phải +N).
- **Thoại khi rảnh** mặc định mỗi 300 giây (5 phút). Mọi thao tác (click, kéo, nhấn giữ, đổi trang phục / nhân vật,
  bật-tắt Hover Mode, đổi cài đặt...) đều đếm lại từ đầu. Chỉnh trong **Cài đặt** (ô số + hộp chọn **Phút / Giây**;
  đổi đơn vị thì số tự quy đổi, ví dụ `300 Giây` ↔ `5 Phút`; tối thiểu 1 phút / 10 giây, `0` = tắt) hoặc
  `idle_voice_interval` (luôn tính bằng **giây**, `0` = tắt, cho phép 10 – 86400) cùng `idle_voice_unit` (`min` | `sec`,
  chỉ là đơn vị hiển thị, được nhớ cho lần mở Cài đặt sau). Tạm dừng hoàn toàn trong Focus Mode.
- **Thông báo hệ thống và lời thoại tách dòng riêng** trong bong bóng: thông báo (cộng điểm thân mật, hộp quà, trao nhẫn,
  bật/tắt Hover Mode, Focus Mode...) là dòng chữ **nhỏ, nghiêng, màu chàm** nằm trên cùng, ngăn bằng một đường kẻ mảnh với
  lời thoại của nhân vật ở dưới. Thông báo hộp quà: *"Có quà tặng cho {tên tàu}"*.
- Tên mục trên Wiki có thể khác dự kiến. Lệnh `python -m src.scraper "Nagato"` có mục *Mục thoại điều khiển* cho
  biết mục nào đã nhận diện được và liệt kê các mục chưa phân loại; nếu thiếu, bổ sung luật ở `src/models.py`
  (`_VOICE_RULES`).
- Tiếng của câu mới luôn ngắt câu cũ (kể cả câu cũ còn đang tải), nên giọng không bao giờ chồng lên nhau.

### Điểm tương tác, bậc Affinity và hộp quà Present

- Mỗi nhân vật có **điểm tương tác** riêng (lưu trong `interaction_counts`, khoá theo tên tàu nên đổi trang phục
  không mất điểm). Chạm mốc **50 / 100 / 150** có thông báo thăng cấp trên bong bóng.
- **Oath Skin** (trang phục cưới) được nhận diện theo từ khoá `oath` / `wedding` / `誓约` trên tên trang phục, tên
  phụ và tên nhóm thoại đã ghép được (không cần làm mới cache); đang mặc nó thì click 5 lần luôn ra `Affinity (Love)`.
- Mỗi **1000 điểm** (1000, 2000, 3000...) một **hộp quà** hiện phía trên đầu nhân vật (bên phải; nhấp nhô 60 FPS).
  Click vào để mở: nói `Present`. Quà chưa mở được giữ lại trong `pending_gifts`; đã mở chuyển sang
  `claimed_gifts` nên không bao giờ tặng lại cùng một mốc. Bấm hộp quà không dính tới kéo / nhấn giữ / đếm click.
- Điểm được ghi vào `config.yaml` **sau 1,5 s** kể từ lần tăng cuối (gộp các lần ghi) và luôn được ghi nốt khi thoát.
- **Cài đặt → Nhân vật hiện tại** hiện điểm, bậc đang áp dụng, mốc quà kế tiếp và nút **Đặt lại điểm tương tác nhân
  vật này** (có hộp thoại xác nhận; xoá luôn lịch sử hộp quà của nhân vật đó).

### Nhẫn Tuyên Thệ (Promise Ring)

Khi đạt **150 điểm** (bậc Love) trên **trang phục thường**, một **chiếc nhẫn** (vàng ánh bạc, đính kim cương, lấp lánh) hiện
phía trên đầu nhân vật, **lệch trái**; hộp quà (nếu có) lệch phải nên hai biểu tượng không chồng lên nhau.

- **Điều kiện hiện** (phải đủ cả ba, hàm `Controller.should_show_oath_ring`): điểm ≥ 150 · nhân vật chưa nằm trong
  `oathed_characters` · trang phục đang mặc **không** phải Oath Skin. Đổi sang Oath Skin thì nhẫn ẩn ngay; về trang phục
  thường (mà chưa trao) thì hiện lại.
- **Kéo thả**: nhấn giữ nhẫn rồi kéo; nhẫn đi theo con trỏ (kèm vài hạt sáng bay theo đuôi). Trong lúc cầm nhẫn: cửa sổ
  nhân vật **không** bị kéo, bộ đếm nhấn giữ 1,5 s (Pledge) **không** chạy, và **không** cộng vào chuỗi click 1–5 hay điểm
  tương tác. Thả **trúng khung nhân vật** → nghi thức; thả **ra ngoài** → nhẫn bay về ô neo mượt mà (ease-out, ~0,28 s). Nhẫn
  bị kẹp trong khung cửa sổ khi kéo ra xa (nhìn thấy được), nhưng chỉ thả *trúng nhân vật* mới tính. Hover Mode bật thì nhẫn
  xuyên chuột như mọi thứ khác; bật giữa lúc đang kéo sẽ huỷ thao tác và nhẫn bay về.
- **Nghi thức** (tối thiểu ~3,8 giây, **kéo dài cho tới khi câu thoại Pledge chạy hết**): ngay lúc thả nhẫn trúng nhân vật, một **vầng hào quang vàng – hồng** lan tỏa mềm từ tâm
  nhân vật trong 0,8 giây đầu; **55 – 75 cánh hoa anh đào** (cỡ 12 – 24 px, vẽ bằng đường cong Bezier có khía ở đầu cánh,
  gradient hồng phấn – trắng – hồng đào đậm, viền sáng, xoay và **lật 3D** khi rơi) bắn tỏa lên rồi chao lượn rơi chậm,
  cùng **30 – 40 hạt sáng lấp lánh** và vài trái tim (mô phỏng hạt `particles.py` tính theo thời gian thực, tối đa 260
  hạt, vẽ trên vòng lặp 60 FPS và nhân cùng độ mờ của cửa sổ). Phần mở màn 3,8 giây giữ nguyên; nếu giọng nói còn dài
  hơn thì mưa cánh hoa và hạt sáng **nhẹ hơn** tiếp tục rơi cho tới lúc giọng hết rồi tắt êm trong chưa đầy 1 giây
  (giọng ngắn hơn 3,8 giây thì hiệu ứng vẫn đủ 3,8 giây). **Bong bóng thoại cũng ở lại** tới khi giọng hết (rồi tắt sau
  1 giây) thay vì tắt theo hẹn giờ chữ. Độ dài giọng chỉ biết sau khi tải + giải mã xong nên lúc đầu giữ với chốt chặn
  30 giây, rồi hẹn lại theo độ dài thật; không có tiếng (tắt âm lượng, câu không có file giọng, lỗi tải / loa) thì chạy
  theo nhịp mặc định; bấm nhân vật / có câu thoại mới chen vào thì thôi giữ ngay;
  nhân vật nói **`Pledge`** (luôn lấy từ trang phục mặc định) kèm thông báo *"Đã trao Nhẫn Tuyên Thệ cho …!"*; tên nhân vật
  được ghi **ngay** vào `oathed_characters` trong `config.yaml` (không chờ hẹn giờ) và nhẫn **ẩn vĩnh viễn**.
- **Gắn với tên nhân vật**, không gắn với trang phục: đã trao nhẫn thì đổi sang bất kỳ trang phục nào vẫn là đã kết hôn.
- **Mở khóa thoại sau kết hôn**: nếu Wiki có mục thoại dành riêng cho nhân vật đã kết hôn (tên chứa `oath` / `vow` /
  `married` / `wedding`, ví dụ `Affinity (Love) (Oath)`), các mục đó **bị ẩn trước khi trao nhẫn** và được mở khóa sau đó
  (hoặc khi đang mặc Oath Skin), nên click 5 lần sẽ nghe đầy đủ. `Pledge` không bao giờ bị khóa. Wiki không có mục nào như
  vậy thì không có gì bị khóa. Kiểm chứng bằng `python -m src.scraper "<Tàu>"` (mục *Nghi thức trao nhẫn*).
- **Cài đặt → Nhân vật hiện tại** có dòng *Trạng thái Tuyên thệ*: *Chưa trao nhẫn* / *Đã trao nhẫn 💍* / *Đang mặc Oath Skin*.
  Nút **Đặt lại điểm tương tác nhân vật này** giờ xoá cả điểm, lịch sử hộp quà **và gỡ nhân vật khỏi `oathed_characters`**
  để trải nghiệm lại nghi thức (nhẫn hiện lại khi đủ 150 điểm). Cũng có thể xoá tên khỏi danh sách trong `config.yaml`.

### Focus Mode

Menu → **Focus Mode...** → nhập giờ : phút : giây (tối đa 23:59:59) → **Bắt đầu**. Nhân vật tự bật **Hover Mode**, hiện
khung **⏳ đếm ngược** phía trên đầu (và trên tooltip icon khay), nói `Start mission`. Trong lúc đó phím tắt Hover bị
**khóa** (bấm sẽ nháy viền khung đếm ngược; công tắc Hover trong Cài đặt bị vô hiệu hóa) và thoại khi rảnh tạm dừng.
Hết giờ: tự tắt Hover Mode, nói `Return from mission` kèm thông báo hoàn thành. Muốn dừng sớm: chuột phải vào **icon khay
hệ thống** → **Hủy Focus Mode** (có hỏi xác nhận). Thời gian tính theo đồng hồ đơn điệu nên không bị lệch; máy ngủ rồi
dậy thì hết giờ ngay. Cần có icon khay (nếu không sẽ không bắt đầu được vì không còn cách huỷ).

### Cài đặt

Menu → **Cài đặt...** (cửa sổ duy nhất, luôn nổi lên trên, đóng không thoát ứng dụng). Các công tắc (luôn trên cùng /
lơ lửng / lật ngang / Hover Mode), ngôn ngữ và nút ghi phím áp dụng ngay. Các **ô số** — kích thước **20–300 %**, độ
trong suốt **10–100 %**, âm lượng **0–100** (đổi cả khi câu thoại đang phát) và thoại khi rảnh — được áp dụng khi bấm
**Áp dụng** hoặc nhấn **`Enter`**: ghi ngay vào `config.yaml` và cập nhật nhân vật / âm thanh tức thì, nhưng **không đóng
cửa sổ**. Cửa sổ chỉ đóng bằng nút **Đóng**, nút **X** hoặc `Esc` (chỉnh dở mà chưa Áp dụng thì bị bỏ). Ngoài ra còn có
ngôn ngữ, mở Hướng dẫn và khung trạng thái nhân vật.

### Trang phục, độ trong suốt, Hover Mode

- **Nhớ trang phục**: đổi trang phục (hoặc thoát) là tên trang phục được ghi vào `skin_name`; lần mở sau tự mặc
  lại đúng bộ đó. Tên không còn tồn tại hoặc ảnh không tải được thì quay về trang phục mặc định.
- **Độ trong suốt**: **Cài đặt** (10 – 100 %) hoặc `opacity` trong `config.yaml` (0.1 – 1.0). Áp cho nhân vật, hộp quà
  và khung đếm ngược; bong bóng thoại vẫn rõ chữ.
- **Hover Mode** (`F12` mặc định): chuột **xuyên qua** nhân vật xuống ứng dụng bên dưới, không kéo / nhấp /
  mở menu được. Bật/tắt bằng phím tắt toàn cục ở bất kỳ ứng dụng nào, hoặc công tắc trong **Cài đặt**. Luôn khởi động
  ở trạng thái TẮT. Đổi phím trong **Cài đặt** bằng nút ghi phím: nhấn một **phím đơn** (F1–F24, chữ, số, Insert,
  Delete, Home...), một **tổ hợp** (Ctrl/Alt/Shift/Win + phím) hoặc một **nút chuột** (**giữa / Mouse 4 / Mouse 5**;
  chuột trái / phải không gán được; `Esc` đứng một mình = huỷ). Cũng có thể sửa `hover_hotkey`, lưu theo định dạng có
  tiền tố tách bạch bàn phím và chuột: `key:F12`, `key:Ctrl+Alt+H`, `mouse:middle`, `mouse:x1` (Mouse 4), `mouse:x2`
  (Mouse 5); cấu hình cũ không tiền tố (`F12`, `Mouse 4`...) vẫn đọc được và được chuẩn hoá khi lưu. **Lưu ý**:
  *phím bàn phím* được gán bị chiếm ở mọi ứng dụng khi chương trình chạy (phím chữ đứng một mình sẽ không gõ được; F12
  sẽ mất tác dụng với DevTools của trình duyệt). *Nút chuột* thì chỉ được **lắng nghe, không bao giờ bị chặn** — nó vẫn
  hoạt động bình thường ở ứng dụng khác (ví dụ Mouse 4 vẫn là *Back*). Giao diện có ghi chú; nếu vướng hoặc phím đã bị
  ứng dụng khác chiếm thì đổi phím khác, phím cũ được giữ nguyên.

## Thoại riêng theo trang phục

Nhiều trang phục có bộ thoại và giọng nói riêng (mục riêng trên trang `<Tàu>/Quotes`). Ứng dụng ghép từng
trang phục với mục thoại của nó rồi:

- **Nhấp chuột**: chỉ lấy câu thoại của trang phục đang mặc (Idle / Touch / Details), **không trộn** với trang phục
  mặc định. (Click 5 lần giờ phát thoại "Affinity" theo điểm tương tác; "Special Touch" thuộc cú click 4 lần.)
- **Đổi trang phục (`J`/`K`/menu)**: hiện "Đã đổi sang trang phục: …", khoảng 1 giây sau tự nói câu giới thiệu bộ đồ
  (ưu tiên Acquisition → Login → Self Introduction → Ship Description) kèm giọng nói. Bấm đổi liên tiếp thì chỉ
  trang phục cuối cùng nói. Tắt bằng `skin_voice: false` trong `config.yaml`.
- Trang phục không có mục thoại riêng: khi đổi thì im lặng, còn nhấp chuột vẫn dùng thoại của trang phục mặc định.

Thư viện ảnh của Wiki đặt tên trang phục theo **mã chủ đề trong tên file** (Wedding, Christmas, RaceQueen,
Hot Springs…), còn mục thoại dùng **tên chính thức** (Starlight Oath, Reindeer Master, Wind Catcher…), nên việc ghép
(`src/skinmatch.py`) đi qua nhiều lớp, từ chắc chắn tới phỏng đoán:

1. Trang phục mặc định ↔ mục "Default".
2. **Biến thể** (ví dụ `Hot SpringsCN` là bản CN của `Hot Springs`) dùng chung thoại với bản gốc.
3. Tên hoặc tên phụ trùng khớp; rồi giống nhau về từ ngữ (có quy ước Wedding = Oath).
4. **Theo thứ tự phát hành** (cả hai trang đều liệt kê theo thứ tự này): các mục đã ghép chắc chắn làm mốc; phần
   còn lại ghép tuần tự, phần dư ở cuối được coi là bộ mới nhất chưa có thoại.

Thông báo đổi trang phục hiển thị **tên chính thức** nếu ghép được (ví dụ "Starlight Oath" thay vì "Wedding").
Với Enterprise, 10 trang phục chính ghép đúng, `Hot SpringsCN` dùng chung thoại với `Hot Springs`, còn
`Highspeed Etoile` (bộ mới, chưa có thoại) giữ thoại mặc định. Xem kết quả ghép của một nhân vật bằng:

```bat
python -m src.scraper "Enterprise"
```

Bảng "Thoại riêng theo trang phục" cho biết mỗi trang phục khớp với mục thoại nào (kèm số câu, số câu có giọng) và
liệt kê mục thoại chưa ghép được. Mục ghép bằng phỏng đoán theo thứ tự được đánh dấu `[ĐOÁN ...]` — nếu thấy sai với tàu nào, hãy gửi bảng này
để chỉnh; tạm thời có thể tắt bằng `skin_voice: false` (chỉ tắt phần tự nói khi đổi trang phục). Dữ liệu cache từ bản cũ được tự làm mới đúng một lần để lấy tên phụ.

## Menu chuột phải & icon khay hệ thống (dùng chung một menu)

Chọn nhân vật... · Trang phục tiếp theo [J] · Trang phục trước [K] · **Focus Mode...** (↔ **Hủy Focus Mode** khi đang chạy) ·
Mở thư mục dữ liệu · **Cài đặt...** · Thoát

(Các công tắc luôn trên cùng [T] / lơ lửng [F] / lật ngang [S] vẫn dùng được bằng phím tắt và nằm trong Cài đặt.)

## `config.yaml` (đặt cạnh file .exe, UTF-8)

```yaml
ship_name: Nagato         # tên tàu trên Wiki: Enterprise, Belfast, New Jersey, ...
skin_name: ''             # trang phục đang mặc (tự ghi khi đổi/thoát); trống = mặc định
language: vi              # vi | en
scale: 1                  # 1.0 ≈ cao 600 px (0.2 – 3.0, tức 20% – 300%)
floating: true
always_on_top: true
audio_volume: 50          # 0 = tắt tiếng (và không tải file âm thanh)
skin_voice: true          # tự nói câu thoại riêng của trang phục khi đổi trang phục
flipped: false
opacity: 1                # độ trong suốt của nhân vật (0.1 – 1.0)
hover_hotkey: key:F12    # phím / nút chuột TOÀN CỤC bật/tắt Hover Mode: key:F12, key:Ctrl+Alt+H, mouse:middle, mouse:x1, mouse:x2
idle_voice_interval: 300  # giây không tương tác trước khi tự nói Task/Mail/Commission (0 = tắt)
idle_voice_unit: min      # đơn vị hiển thị trong Cài đặt: min (Phút) | sec (Giây) — giá trị thật luôn tính bằng giây
interaction_counts: {}    # điểm tương tác từng nhân vật (chương trình tự ghi)
pending_gifts: {}         # mốc hộp quà đang chờ mở, ví dụ  Nagato: [1000]
claimed_gifts: {}         # mốc hộp quà đã mở
oathed_characters: []     # các nhân vật đã được trao Nhẫn Tuyên Thệ (theo tên tàu)
focus_last_seconds: 1500  # thời lượng Focus Mode nhập gần nhất
```

**Lưu file là áp dụng ngay** (chương trình theo dõi file bằng `QFileSystemWatcher`, không polling).
Các thay đổi từ menu/phím tắt cũng được ghi ngược lại vào file này.

## Cập nhật nhanh (`update_and_build.bat`)

Để lên bản mới mà **không xoá thư mục dự án**: kéo file `.zip` bản cập nhật (bản đầy đủ, có `main.py` và `src\`)
lên biểu tượng `update_and_build.bat`; hoặc nhấp đúp rồi kéo/nhập đường dẫn khi được hỏi; hoặc chạy
`update_and_build.bat "đường\dẫn\bản-mới.zip"`. Script lần lượt:

1. **Sao lưu** `config.yaml` hiện có vào `backup\config_<ngày_giờ>.yaml` (không sao lưu được thì dừng ngay).
2. Giải nén vào thư mục tạm `.update_tmp\` (tự nhận cả zip có thư mục gốc `MoeMoeSecretary\`).
3. Đồng bộ mã nguồn bằng `robocopy /E`: `src\`, `assets\`, `tools\`, `tests\`, `main.py`, `MoeMoeSecretary.spec`,
   `requirements.txt`, `requirements-dev.txt`, `build_exe.bat`, `README.md`, `.gitignore`. Chỉ **ghi đè/thêm**, không xoá gì.
4. **Không bao giờ đụng tới** `config.yaml`, `cache\`, `dist\`, `.venv\` / `venv\`. Config mẫu của bản mới được lưu
   thành `config.yaml.new` để bạn đối chiếu các mục mới (các mục thiếu sẽ tự được bổ sung khi chương trình ghi lại file).
5. Kích hoạt môi trường ảo có sẵn (`.venv` hoặc `venv`; chưa có thì tạo `.venv`), chạy `pip install -q -r requirements.txt
   -r requirements-dev.txt`, xoá thư mục `build\` tạm rồi `pyinstaller --noconfirm --clean MoeMoeSecretary.spec` →
   `dist\MoeMoeSecretary.exe`.

Nên thoát ứng dụng trước khi chạy (file `.exe` đang mở không ghi đè được; script sẽ nhắc). Nếu bản cập nhật có
`update_and_build.bat` khác, bản mới được lưu thành `update_and_build.bat.new` (script không tự ghi đè lên chính nó
khi đang chạy) — đổi tên để dùng từ lần sau.

## Cấu trúc dự án

```
main.py                    điểm vào
config.yaml                cấu hình mẫu (bản chạy thật nằm cạnh .exe)
requirements.txt           thư viện chạy (requirements-dev.txt: pyinstaller, psutil)
build_exe.bat              build một cú nhấp chuột
update_and_build.bat       cập nhật mã nguồn từ file .zip rồi build lại .exe (giữ config.yaml, cache, .venv)
MoeMoeSecretary.spec       cấu hình PyInstaller (onefile, windowed, loại module thừa)
src/
  paths.py                 đường dẫn an toàn khi đóng băng (Path(sys.executable).parent)
  config.py                đọc/ghi config.yaml (UTF-8, tự tạo bản mặc định, có chú thích tiếng Việt)
  locales.py               từ điển vi/en siêu nhẹ
  models.py / errors.py    dataclass Ship/Skin/Quote, nhận diện tên mục thoại (voice_matches) và các lỗi
  scraper.py               bộ thu thập Azur Lane Wiki (fallback nhiều lớp)
  skinmatch.py             ghép trang phục <-> mục thoại riêng của nó
  cache.py                 cache ổ cứng + thu nhỏ ảnh bằng Pillow + tải trước trọn bộ giọng nói (dấu mốc)
  audio.py                 phát giọng nói bằng miniaudio
  workers.py               tác vụ nền (QThreadPool): hàng đợi chính 2 luồng, hàng đợi tải giọng nói 1 luồng, chống trùng key
  overlay.py               cửa sổ nhân vật (không viền, trong suốt, kéo thả, lơ lửng 60 FPS dưới-pixel, độ mờ, Hover Mode, hộp quà, khung đếm ngược)
  overlay_layout.py        hình học thuần của cửa sổ: các hàng biểu tượng / đếm ngược xếp dọc phía trên đầu, không đè nhau
  overlay_fx.py            hàm vẽ bằng QPainter: hộp quà, nhẫn, khung đếm ngược, hạt
  affinity.py              điểm tương tác, bậc Stranger/Friendly/Like/Love, mốc quà, trạng thái tuyên thệ (thuần tính toán)
  particles.py             mô phỏng hạt cánh hoa / trái tim / tia sáng cho nghi thức trao nhẫn (thuần tính toán)
  timeutil.py              tiện ích thời gian Focus Mode
  bubble.py                bong bóng thoại
  tray_menu.py             menu chuột phải + icon khay
  help_dialog.py           cửa sổ Trợ giúp
  settings_dialog.py       cửa sổ Cài đặt + nút ghi phím / nút chuột (KeyBindButton)
  focus_dialog.py          hộp thoại đặt thời gian Focus Mode
  controller.py            nối mọi thứ lại
  keyspec.py               đọc chuỗi phím tắt ("key:F12", "mouse:x1"; nhận cả "F12", "Mouse 4") -> mã Windows (thuần Python)
  icons.py, winutil.py     icon vẽ bằng code; "luôn trên cùng", xuyên chuột, phím tắt toàn cục (user32)
tools/make_icon.py         sinh assets/icon.ico
tools/measure_resources.py đo RAM/CPU bằng psutil
tools/diagnose_wiki.py     chẩn đoán lỗi truy cập Wiki (403...)
tests/                     kiểm thử ngoại tuyến (scraper, luồng tải, config, locales, nhận diện thoại, tải trước giọng nói, hạt nghi thức);
                           test_ui_qt.py kiểm thử giao diện Qt không cần màn hình (`QT_QPA_PLATFORM=offscreen`; tự bỏ qua nếu thiếu PySide6)
```

## Cách lấy dữ liệu từ Wiki

Các trang HTML của Wiki (`/wiki/...`) được bảo vệ bởi **Anubis** (thử thách JavaScript chống bot) nên chương
trình không đọc được chúng. Vì vậy mọi dữ liệu được lấy qua **MediaWiki API** (`/w/api.php`), giao diện
chính thức để chương trình đọc Wiki, rồi ảnh/giọng nói được tải từ máy chủ ảnh `azurlane.netojuu.com`.
Chương trình **không** cố giải hay vượt thử thách chống bot.

1. Tìm trang tàu: thử các biến thể tên (`new jersey` → `New Jersey`), theo chuyển hướng, rồi dự phòng bằng tìm
   kiếm gần đúng; xác nhận đó là trang tàu (dùng `Template:Ship` hoặc có trang con `/Quotes`, `/Gallery`).
2. **Câu thoại**: HTML của `<Tàu>/Quotes` (qua `action=parse`). Trang liệt kê lần lượt nhóm tiếng Anh, Trung,
   Nhật (mỗi nhóm lặp lại "Default Skin" + từng trang phục); chỉ lấy nhóm đầu (tiếng Anh), giữ nguyên lời gốc.
   Link giọng nói lấy từ cột *VO* (`.ogg`).
3. **Ảnh/trang phục**: HTML của trang chính và `<Tàu>/Gallery` — đọc từng tab trang phục, loại ảnh icon/chibi/nền
   (BG), đổi link thumbnail về ảnh gốc. Dự phòng cuối: tìm `File:<Tàu>.png` bằng API.
4. Mọi thứ được lưu vào `cache\` nên mỗi nhân vật chỉ tải một lần; ảnh trang phục chỉ tải khi bạn chuyển tới nó.
   Mỗi nhân vật mất khoảng 5–6 lần gọi API, tuần tự, chỉ một lần duy nhất.

Nếu Wiki đổi cấu trúc trang, chạy thử để xem chương trình thấy gì:

```bat
python -m src.scraper "Enterprise" --dump dump
```

Lệnh này in số trang phục/câu thoại tìm được và lưu HTML gốc vào thư mục `dump\` để chỉnh bộ chọn
trong `src/scraper.py` (`parse_quotes`, `parse_skins`).

## Vì sao nhẹ

| Ràng buộc | Cách thực hiện |
|---|---|
| RAM < 1 GB (mục tiêu 80–200 MB) | PySide6 gốc (không Electron/Chromium); chỉ giữ **một** pixmap trang phục đang hiển thị, đổi trang phục là giải phóng pixmap cũ + `gc.collect()`; nhập muộn `httpx`/`bs4`/`PIL`/`miniaudio` |
| Ảnh lớn | Ảnh Wiki (2000+ px) được cắt viền trong suốt và thu nhỏ ≤ 800 px bằng Pillow **trước** khi vào cache/giao diện |
| CPU ≈ 0 khi nghỉ | Hoàn toàn hướng sự kiện; chỉ có một timer 16 ms (~60 FPS) khi có thứ đang chuyển động (lơ lửng, hộp quà nhấp nhô, viền đếm ngược nháy) và tắt hẳn khi không còn; nhân vật lơ lửng bằng cách vẽ ở toạ độ **dưới-pixel** (`painter.translate(0.0, dy)` + lọc song tuyến tính) với `dy` tính từ `perf_counter` ngay lúc vẽ, cửa sổ đứng yên với đệm trong suốt ±16 px (không bao giờ `move()` khi lơ lửng), ảnh scale sẵn một lần; thiết bị âm thanh chỉ mở lúc phát |
| Không đơ giao diện | Mạng + đọc/ghi file chạy trên luồng nền; kết quả cũ (do đổi nhân vật nhanh) bị bỏ qua; tải trước giọng nói chạy ở luồng riêng nên không làm chậm việc đổi trang phục |
| .exe gọn | `PySide6-Essentials`, `.spec` loại QtWebEngine/Qt3D/QtQuick/QtQml/matplotlib/numpy/scipy/pandas… và DLL OpenGL mềm |

Đo thực tế sau khi build: `python tools\measure_resources.py` (cộng cả hai tiến trình của bản `--onefile`).

## Xử lý sự cố

- **"Wiki từ chối truy cập (lỗi 403)"**: Wiki chặn client tự động. Ứng dụng chỉ dùng API chính thức và **không
  thử lại dồn dập** khi bị 403; nó cũng **không** cố vượt thử thách chống bot. Nếu API cũng bắt đầu bị chặn,
  chạy `.venv\Scripts\python.exe tools\diagnose_wiki.py` (cần chạy `build_exe.bat` ít nhất một lần để có `.venv`)
  rồi xem `wiki_diagnose.txt`; chi tiết phản hồi 403 cũng nằm trong `moe_moe_secretary.log`.
- **"Không kết nối được tới Wiki"**: kiểm tra mạng/tường lửa/proxy; lỗi tạm thời (429/5xx) được thử lại một lần.
- **Một thoại điều khiển (Start mission, Pledge...) không phát**: tên mục trên Wiki có thể khác dự kiến — chạy
  `python -m src.scraper "<Tàu>"` và xem mục *Mục thoại điều khiển* (xem phần trên).
- **Không có tiếng**: kiểm tra `audio_volume` > 0. `miniaudio` giải mã Vorbis/MP3/WAV/FLAC; file Opus sẽ bị bỏ qua (xem `moe_moe_secretary.log`).
- **Muốn tải lại dữ liệu một nhân vật**: xoá thư mục của nhân vật đó trong `cache\` (và dòng tương ứng trong `cache\index.json`, hoặc xoá cả `index.json`).
- **Antivirus báo nhầm file .exe** (thường gặp với PyInstaller `--onefile`): build từ mã nguồn trên máy bạn, hoặc dùng chế độ chạy từ mã nguồn ở trên.
- Nhật ký lỗi: `moe_moe_secretary.log` cạnh file .exe.

## Ghi chú

Dự án dùng dữ liệu công khai từ Azur Lane Wiki cho mục đích cá nhân; hình ảnh và giọng nói thuộc bản quyền
của Manjuu / Yongshi / Yostar. Chương trình chỉ tải mỗi thứ một lần rồi cache; đừng dùng nó để cào hàng loạt.
