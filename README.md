# OptiBot Mini Clone

Bot hỏi đáp bài hỗ trợ OptiSigns: cào Zendesk, chuyển HTML sang Markdown, nạp delta vào vector store qua API và trả lời kèm URL bài viết. `prompt.txt` giữ nguyên văn theo đề bài.

## Cài đặt và chạy lần đầu

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirement-dev.txt
Copy-Item .env.example .env
```

Điền **một hoặc cả hai** cấu hình AI trong `.env`: `OPENAI_API_KEY` + `VECTOR_STORE_ID`, hoặc `GEMINI_API_KEY` + `GEMINI_FILE_SEARCH_STORE`. Nếu cả hai key có giá trị, OpenAI được ưu tiên. Lần nạp đầu có thể để trống store ID; lưu ID được in ra sau khi chạy lệnh uploader.

Tạo API key tại [OpenAI](https://platform.openai.com/api-keys) hoặc [Google AI Studio](https://aistudio.google.com/apikey). Docker cài runtime dependencies riêng từ `requirement.txt`.

| Lệnh | Tác dụng |
|---|---|
| `python -m app.scraper` | Cào toàn bộ bài (khuyến nghị để tăng độ bao phủ). |
| `python -m app.scraper --limit N` | Cào tối đa N bài để thử nhanh; nội dung ngoài tập này có thể bị trả lời thiếu/sai. |
| `python -m app.scraper --id 123 URL` | Chỉ cào bài theo ID/URL. |
| `python -m app.scraper --check` | Kiểm tra chất lượng Markdown hiện có. |
| `python -m app.uploader` | Nạp tài liệu lần đầu qua API; lưu lại store ID. |
| `python -m app.webui` | Chạy giao diện tại `http://127.0.0.1:8000`. |
| `python -m app.main` | Cào lại, kiểm tra và đồng bộ phần thay đổi; ghi `state/last-run.json`. |

## Lịch chạy, log và triển khai

[Daily index workflow](.github/workflows/daily-index.yml) chạy hằng ngày lúc 03:17 UTC, kiểm tra code, cào lại và upload phần thay đổi. Thêm key và store ID vào **GitHub Actions secrets**; nếu cấu hình cả hai nhà cung cấp thì OpenAI được dùng. Xem log tại **GitHub → Actions → Daily OptiSigns article sync**; mỗi lần chạy lưu `last-run.json` thành artifact 30 ngày.

`Dockerfile` chạy job đồng bộ một lần rồi thoát. `Dockerfile.web` chạy giao diện/API trên cổng 8000. Workflow [deploy](.github/workflows/deploy.yml) chạy quality checks, đẩy image lên ECR và tạo/cập nhật dịch vụ Amazon ECS Express Mode. Chọn `AI_PROVIDER=openai` hoặc `gemini`; API key của web được đọc từ AWS Secrets Manager. Thiết lập GitHub OIDC và các vai trò/biến theo [hướng dẫn deploy](.github/DEPLOYMENT.md). ECS Express Mode tạo ALB và Fargate; xem chi phí trước khi triển khai. AWS và API AI có thể phát sinh phí.

## Đề bài và kiểm tra

Project đáp ứng các phần scrape/Markdown, nạp vector store qua API, hỏi đáp có URL, daily job, Docker và log. Chạy `python -m pytest -q` để kiểm tra scraper và đồng bộ delta bằng client giả lập. Bài yêu cầu thêm ảnh bot trả lời câu hỏi mẫu có URL được trích dẫn; sau khi chạy với store thật, lưu ảnh vào `docs/screenshots/assistant-answer.png` và đính kèm khi nộp. Chưa có ảnh kiểm chứng trong repo hiện tại.
