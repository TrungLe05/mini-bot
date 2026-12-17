# OptiBot Mini Clone

Chatbot hỏi đáp trên tài liệu hỗ trợ OptiSigns. Web app đã deploy tại [optibot-support.onrender.com](https://optibot-support.onrender.com). Scraper lấy bài Zendesk, làm sạch thành Markdown; uploader đồng bộ nội dung mới/thay đổi vào Gemini File Search hoặc OpenAI Vector Store qua API. `prompt.txt` được giữ nguyên theo đề. Cần Git và Python 3.12; Docker chỉ cần nếu chạy container.

## Cài đặt và chạy local

```powershell
git clone https://github.com/TrungLe05/mini-bot.git
cd mini-bot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirement-dev.txt
Copy-Item .env.example .env
```

Nếu PowerShell chặn `Activate.ps1`, chỉ mở quyền thực thi cho terminal hiện tại rồi kích hoạt lại: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

Điền key và store ID vào `.env`: dùng `GEMINI_API_KEY` + `GEMINI_FILE_SEARCH_STORE` hoặc `OPENAI_API_KEY` + `VECTOR_STORE_ID`. Nếu cả hai key có giá trị, OpenAI được ưu tiên. Tạo key tại [Google AI Studio](https://aistudio.google.com/apikey) hoặc [OpenAI](https://platform.openai.com/api-keys). Lần đầu, để trống store ID; uploader tạo store và in tên/ID để lưu lại vào `.env`.

| Lệnh                                                                                             | Tác dụng                                                                   |
| ------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------- |
| `python -m app.scraper`                                                                          | Cào toàn bộ bài support, chuyển sang Markdown và kiểm tra file.            |
| `python -m app.scraper --limit N`                                                                | Chỉ cào tối đa N bài để thử nhanh.                                         |
| `python -m app.scraper --id https://support.optisigns.com/hc/en-us/articles/57946980891027-Zoom` | Chỉ cào bài theo ID hoặc URL; nhận nhiều ID/URL.                           |
| `python -m app.scraper --check`                                                                  | Kiểm tra chất lượng các file Markdown đã có.                               |
| `python -m app.uploader`                                                                         | Upload lần đầu; tạo store nếu chưa cấu hình ID. Chạy lại để đồng bộ delta. |
| `python -m app.main`                                                                             | Chạy một lượt scrape, kiểm tra và upload delta; cần store ID đã tạo.       |
| `python -m app.webui`                                                                            | Mở UI local tại `http://127.0.0.1:8000`.                                   |

Để chạy giao diện, mở một terminal riêng sau khi đã index tài liệu. Docker job chạy một lượt rồi thoát: `docker build -t optibot-indexer -f Dockerfile .` sau đó `docker run --rm --env-file .env optibot-indexer`.

## Daily job, logs và deploy

GitHub Actions chạy daily index **mỗi ngày 23:30 giờ Việt Nam (16:30 UTC)**; có thể chạy ngay tại **Actions → Daily OptiSigns article sync → Run workflow**. Thêm key/store ID của provider đã chọn vào **GitHub → Settings → Secrets and variables → Actions**. Job cào lại toàn bộ, nhưng chỉ upload bài mới/thay đổi; log số bài `added`, `updated`, `skipped` và chunk ước tính. Chiến lược chia chunk thực tế do provider quản lý.

Xem [log của lần chạy mẫu thành công](https://github.com/TrungLe05/mini-bot/actions/runs/49992922454): mở job **scrape-and-sync** để xem log từng bước. Tải artifact `daily-index-49992922454` và giải nén để xem `state/last-run.json` (kết quả tóm tắt lần chạy). Web service dùng `render.yaml` + `Dockerfile.web`; GitHub Actions chạy kiểm tra trước khi Render tự deploy commit mới.

<details>
<summary>Ảnh kiểm chứng câu hỏi mẫu, citations</summary>

**Câu hỏi và câu trả lời:**

![OptiBot trả lời câu hỏi cách thêm video](docs/screenshots/optibot-support.onrender.com.png)

</details>
