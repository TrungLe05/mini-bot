# Deploy lên AWS App Runner

## Chuẩn bị AWS

1. Tạo ECR repository, ví dụ `mini-support-chat`, cùng Region sẽ dùng cho App Runner.
2. Tạo GitHub OIDC provider và IAM role. Trước khi service ARN được cấu hình, workflow chỉ build/push image lên ECR; lần đầu chưa cần App Runner service.
3. Push nhánh `main` để workflow kiểm tra code và đưa image tag `latest` lên ECR. Sau đó tạo App Runner service từ image này, tắt automatic deployment và dùng port `8000`.
4. Đặt runtime environment variables trong App Runner:
   - Bắt buộc: `WEB_HOST=0.0.0.0`, `WEB_PORT=8000`.
   - Chọn một AI: `OPENAI_API_KEY` và `VECTOR_STORE_ID`, hoặc `GEMINI_API_KEY` và `GEMINI_FILE_SEARCH_STORE`.
   - Model tùy chọn: `OPENAI_MODEL`, `GEMINI_MODEL`. Nếu có cả hai API key, ứng dụng chọn OpenAI.
5. Lưu API key bằng App Runner **runtime secrets** từ AWS Secrets Manager; cấp instance role quyền đọc đúng secret. Không đặt key trong HTML, Git, image hoặc workflow log.
6. Thêm `APP_RUNNER_SERVICE_ARN` vào GitHub Actions secrets. IAM role cần quyền push image vào đúng ECR repository và gọi `apprunner:StartDeployment` cho đúng service.

## GitHub Actions settings

Repository **Variables**:

| Variable | Ví dụ |
|---|---|
| `AWS_REGION` | `us-east-1` |
| `ECR_REPOSITORY` | `mini-support-chat` |
| `OPENAI_MODEL` | `gpt-4o-mini` (tùy chọn) |
| `GEMINI_MODEL` | model Gemini đang dùng (tùy chọn) |

Repository **Secrets**:

| Secret | Mục đích |
|---|---|
| `AWS_ROLE_ARN` | IAM role cho GitHub OIDC |
| `AWS_ACCOUNT_ID` | AWS account chứa ECR/App Runner |
| `APP_RUNNER_SERVICE_ARN` | App Runner service cần deploy |
| `OPENAI_API_KEY`, `VECTOR_STORE_ID` | Dùng OpenAI cho daily sync (nếu chọn) |
| `GEMINI_API_KEY`, `GEMINI_FILE_SEARCH_STORE` | Dùng Gemini cho daily sync (nếu chọn) |

`deploy.yml` chạy quality checks, build `Dockerfile.web`, push cả SHA và `latest`, rồi yêu cầu App Runner triển khai image mới. `daily-index.yml` độc lập với web service và gọi `python -m app.main` mỗi ngày. Workflow log hiển thị trong tab **Actions** của GitHub; `last-run.json` được lưu dưới dạng artifact trong 30 ngày. Tạo/đăng ký GitHub repository trước khi link Actions runs vào README.

## Chạy container

```powershell
docker build -t optibot-indexer .
docker run --rm --env-file .env optibot-indexer

docker build -f Dockerfile.web -t optibot-web .
docker run --rm --env-file .env -p 8000:8000 optibot-web
```

Mở `http://localhost:8000` cho UI. Image indexer chạy một lượt rồi thoát; image web phục vụ UI và `/api/ask`.
