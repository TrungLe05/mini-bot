# Deploy giao diện lên AWS ECS Express Mode

> Dùng ECS Express Mode cho tài khoản AWS tạo mới. App Runner đã ngừng nhận khách hàng mới từ 30/04/2026. ECS Express Mode sẽ tạo dịch vụ ECS/Fargate, load balancer, security groups và autoscaling cần thiết.

## 1. Tạo GitHub repository

Nếu chưa có repository, tạo repository trên GitHub (không chọn tạo README để tránh xung đột). Theo đề bài, đặt tên không chứa `OptiSigns`; ví dụ `q7-kb-lab`. Nếu người chấm cần mở repository, chọn Public hoặc cấp quyền cho họ. Workspace hiện tại đã có Git repository, nhánh `main` và remote `origin`; không cần chạy `git init`.

Trong PowerShell tại thư mục project, kiểm tra `origin` trước:

```powershell
git branch --show-current
git remote -v
git add .
git status --short
git commit -m "Prepare support bot and deployment workflows"
git push -u origin main
```

Nếu `origin` chưa tồn tại, dùng `git remote add origin https://github.com/OWNER/REPOSITORY.git`. Nếu nó đang trỏ nhầm repository, sửa bằng `git remote set-url origin https://github.com/OWNER/REPOSITORY.git`. Thay `OWNER/REPOSITORY` bằng repo thực tế.

Trước khi commit, kiểm tra danh sách `git status`: `.env`, `articles/` và `state/` phải bị bỏ qua theo `.gitignore`.

## 2. AWS: Region, ECR và ECS roles

Chọn một Region rồi dùng cùng Region cho ECR và ECS. ECS Express Mode dùng default VPC/public subnets nếu không chỉ định VPC; nếu tài khoản không có default VPC, tạo VPC/subnets trước. Image phải sẵn có trong ECR trước khi workflow deploy.

1. Mở **Amazon ECR → Private repositories → Create repository**. Ví dụ tên `mini-support-chat`; lưu tên này để điền GitHub variable `ECR_REPOSITORY`.
2. Tạo **task execution role** trong IAM, trusted service `ecs-tasks.amazonaws.com`, gắn `AmazonECSTaskExecutionRolePolicy`.
3. Tạo **infrastructure role** trusted service `ecs.amazonaws.com`, gắn `AmazonECSInfrastructureRoleforExpressGatewayServices`.
4. Tạo secret trong **AWS Secrets Manager** cho API key sẽ dùng trên web: một secret chứa `OPENAI_API_KEY` hoặc `GEMINI_API_KEY`. Ghi lại ARN. Thêm quyền `secretsmanager:GetSecretValue` cho ARN đó vào task execution role; nếu dùng customer managed KMS key thì cần thêm quyền decrypt key.

AWS ECS Express Mode tự tạo/cập nhật dịch vụ từ container image; workflow cấu hình cổng `8000`, health check `/`, một task `256 CPU / 512 MiB`. Chế độ Express không có phí riêng, nhưng ALB, Fargate, CloudWatch và truyền dữ liệu vẫn được tính phí; cấu hình giữ một task chạy thường trực nên có chi phí nền. Xem [ECS Express Mode](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-overview.html) và [AWS Pricing Calculator](https://calculator.aws/) trước khi tạo.

## 3. AWS: GitHub OIDC role

OIDC dùng thông tin đăng nhập tạm thời; không cần lưu AWS access key trong GitHub. Tạo identity provider một lần trong **IAM → Identity providers → Add provider**:

- Provider type: OpenID Connect
- Provider URL: `https://token.actions.githubusercontent.com`
- Audience: `sts.amazonaws.com`

Tạo GitHub repository trước. Subject claim phụ thuộc ngày tạo/cấu hình repo: repo tạo từ 15/07/2026 trở đi mặc định có owner ID và repository ID; repo cũ thường dùng dạng cũ, trừ khi đã bật immutable subject hoặc được rename/transfer sau ngày đó. Xem **Settings → Actions → General → OIDC subject claim customization** hoặc dùng định dạng được GitHub cấp cho đúng repository. GitHub docs mô tả [cả hai định dạng](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims).

Với repo mới mặc định, lấy claim bằng GitHub CLI:

```powershell
gh api repos/OWNER/REPOSITORY --jq '"repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id):ref:refs/heads/main"'
```

Trong **IAM → Roles → Create role → Web identity**, chọn provider vừa tạo và audience `sts.amazonaws.com`. Sửa trust policy để `sub` bằng chính xác chuỗi claim của repo. Ví dụ dưới đây dành cho repo mới; với repo cũ, dùng `repo:OWNER/REPOSITORY:ref:refs/heads/main` thay cho dòng `sub`:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "Federated": "arn:aws:iam::<ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com"
    },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": "repo:OWNER@OWNER_ID/REPOSITORY@REPOSITORY_ID:ref:refs/heads/main"
      }
    }
  }]
}
```

Gắn permissions policy cho deploy role. Thay các placeholder bằng ARN thật. `GetAuthorizationToken` cần `Resource: "*"`; quyền push được giới hạn vào repository ECR cụ thể.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["ecr:GetAuthorizationToken"],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ecr:BatchCheckLayerAvailability", "ecr:CompleteLayerUpload",
        "ecr:InitiateLayerUpload", "ecr:PutImage", "ecr:UploadLayerPart"
      ],
      "Resource": "arn:aws:ecr:<REGION>:<ACCOUNT_ID>:repository/<ECR_REPOSITORY>"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ecs:CreateCluster", "ecs:RegisterTaskDefinition",
        "ecs:CreateExpressGatewayService", "ecs:UpdateExpressGatewayService",
        "ecs:DescribeExpressGatewayService", "ecs:DescribeClusters",
        "ecs:DescribeServices", "ecs:ListServiceDeployments",
        "ecs:DescribeServiceDeployments", "ecs:TagResource", "ecs:UntagResource"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": "iam:PassRole",
      "Resource": ["<ECS_EXECUTION_ROLE_ARN>", "<ECS_INFRASTRUCTURE_ROLE_ARN>"]
    }
  ]
}
```

## 4. GitHub Actions variables/secrets

Mở **repository → Settings → Secrets and variables → Actions**. Tạo Variables:

| Variable | Giá trị |
|---|---|
| `AWS_REGION` | Region AWS đã chọn |
| `ECR_REPOSITORY` | Tên ECR private repository |
| `ECS_SERVICE_NAME` | Ví dụ `support-chat-prod` |
| `ECS_EXECUTION_ROLE_ARN` | ARN task execution role |
| `ECS_INFRASTRUCTURE_ROLE_ARN` | ARN infrastructure role |
| `AI_PROVIDER` | `openai` hoặc `gemini`; mặc định là `openai` |
| `OPENAI_API_KEY_SECRET_ARN` | ARN API key secret trong Secrets Manager, nếu chọn OpenAI |
| `GEMINI_API_KEY_SECRET_ARN` | ARN API key secret trong Secrets Manager, nếu chọn Gemini |
| `OPENAI_MODEL`, `GEMINI_MODEL` | Tùy chọn; để trống dùng mặc định trong code |

Tạo Secrets:

| Secret | Dùng bởi |
|---|---|
| `AWS_ROLE_ARN` | ARN OIDC deploy role |
| `OPENAI_API_KEY`, `VECTOR_STORE_ID` | Daily indexing nếu dùng OpenAI |
| `GEMINI_API_KEY`, `GEMINI_FILE_SEARCH_STORE` | Daily indexing nếu dùng Gemini |

API key ở AWS Secrets Manager dùng cho web service; API key GitHub Actions dùng cho daily indexing. Có thể đặt cùng một key vào cả hai nơi. Nếu cấu hình cả hai provider cho daily job, code ưu tiên OpenAI. `AI_PROVIDER` chọn provider mà web service nhận.

## 5. Chạy pipeline và kiểm tra

Sau khi tạo ECR, các role và GitHub variables/secrets, push lên `main`. Workflow **Deploy chat service to Amazon ECS Express Mode** sẽ chạy quality checks, build `Dockerfile.web`, push image SHA vào ECR, rồi tạo hoặc cập nhật ECS Express service. URL được ghi vào phần **Summary** của workflow run. Dùng **Actions → Run workflow** để chạy thủ công.

Daily workflow chạy mỗi ngày lúc **03:17 UTC**; GitHub secrets cho provider/store ID phải được cấu hình trước. Log ở **Actions → Daily OptiSigns article sync**, `last-run.json` được lưu thành artifact 30 ngày. Kiểm tra trang `/` trước; câu hỏi mẫu gọi API AI và có thể tiêu thụ quota.

AWS hiện không tính phí riêng cho chế độ Express, nhưng tài nguyên nó tạo (đặc biệt ALB, Fargate, log và network) vẫn được tính phí. Ước lượng trước bằng calculator và xóa ECS service/ECR nếu không tiếp tục dùng.
