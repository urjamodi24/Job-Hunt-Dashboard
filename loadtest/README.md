# Load tests (k6)

k6 runs from its Docker image, so nothing needs installing. Run these from the repo root
in PowerShell.

1. Start a throwaway API on the **test** database, port 8002 (your dev API on 8000 isn't
   touched):
   ```powershell
   docker build -t jobhuntdashboard-api backend
   ```
   ```powershell
   docker run -d --name jobhunt-loadtest-api --network jobhuntdashboard_default -e DATABASE_URL="mysql+aiomysql://jobhunt:<password>@db:3306/jobhunt_test" -e JWT_SECRET="<any 32+ chars>" -p 8002:8000 jobhuntdashboard-api
   ```
2. Create and seed a user (from `backend/`, with `DATABASE_URL` set to your TEST database):
   ```powershell
   curl.exe -X POST localhost:8002/api/v1/auth/register -H "Content-Type: application/json" -d '{\"email\":\"k6-dashboard@example.test\",\"password\":\"k6-load-test-pass\"}'
   ```
   ```powershell
   python -m scripts.seed --email k6-dashboard@example.test --count 10000
   ```
3. Run k6:
   ```powershell
   docker run --rm --network jobhuntdashboard_default -v "${PWD}/loadtest:/scripts:ro" grafana/k6 run -e BASE=http://jobhunt-loadtest-api:8000 -e EMAIL=k6-dashboard@example.test -e PASSWORD=k6-load-test-pass /scripts/dashboard.js
   ```
   ```powershell
   docker run --rm --network jobhuntdashboard_default -v "${PWD}/loadtest:/scripts:ro" grafana/k6 run -e BASE=http://jobhunt-loadtest-api:8000 /scripts/create.js
   ```
4. Clean up:
   ```powershell
   python -m scripts.seed --email k6-dashboard@example.test --delete
   ```
   ```powershell
   docker rm -f jobhunt-loadtest-api
   ```

Results: `docs/perf/k6-local.md`.
