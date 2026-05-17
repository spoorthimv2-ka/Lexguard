# ─── LexGuard Interactive Stack Runner ─────────────────────────────────────────
# This script automates starting the backend, frontend, database, queue, cache,
# and background workers for LexGuard on Windows.

$Host.UI.RawUI.WindowTitle = "LexGuard Stack Manager"

function Show-Header {
    Clear-Host
    Write-Host "=========================================================" -ForegroundColor Cyan
    Write-Host "                LEXGUARD STACK MANAGER                   " -ForegroundColor Green -Bold
    Write-Host "       AI-powered Legal Document Intelligence Platform    " -ForegroundColor Gray
    Write-Host "=========================================================" -ForegroundColor Cyan
}

function Check-Docker {
    Write-Host "[*] Checking if Docker is running..." -ForegroundColor Yellow
    docker info > $null 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[!] Docker Desktop is not running. Please start Docker first!" -ForegroundColor Red
        return $false
    }
    Write-Host "[+] Docker is active and running." -ForegroundColor Green
    return $true
}

function Check-Venv {
    if (-not (Test-Path ".\.venv")) {
        Write-Host "[*] Python virtual environment (.venv) not found. Creating one..." -ForegroundColor Yellow
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[!] Failed to create virtual environment. Is Python installed and in your PATH?" -ForegroundColor Red
            return $false
        }
    }
    return $true
}

function Start-DockerStack {
    if (-not (Check-Docker)) { return }
    
    Show-Header
    Write-Host "[*] Starting all services via Docker Compose..." -ForegroundColor Yellow
    docker compose up --build -d
    
    if ($LASTEXITCODE -eq 0) {
        Write-Host "`n[+] Services started successfully!" -ForegroundColor Green
        Write-Host "[*] Waiting for PostgreSQL to be healthy to run migrations..." -ForegroundColor Yellow
        
        # Wait for database
        for ($i=0; $i -lt 15; $i++) {
            $status = docker inspect --format='{{json .State.Health.Status}}' lexguard-postgres 2>$null
            if ($status -eq '"healthy"') {
                break
            }
            Start-Sleep -Seconds 2
        }
        
        Write-Host "[*] Running database migrations..." -ForegroundColor Yellow
        docker compose exec fastapi alembic upgrade head
        
        Write-Host "[*] Seeding demo database..." -ForegroundColor Yellow
        docker compose exec fastapi python scripts/seed.py
        
        Write-Host "`n=========================================================" -ForegroundColor Cyan
        Write-Host "  LEXGUARD IS RUNNING (DOCKER MODE)                      " -ForegroundColor Green -Bold
        Write-Host "=========================================================" -ForegroundColor Cyan
        Write-Host "  ► FastAPI backend:     http://localhost:8000" -ForegroundColor White
        Write-Host "  ► Interactive Docs:    http://localhost:8000/docs" -ForegroundColor White
        Write-Host "  ► Celery Flower UI:    http://localhost:5555" -ForegroundColor White
        Write-Host "  ► RabbitMQ Mgmt UI:    http://localhost:15672" -ForegroundColor White
        Write-Host "=========================================================" -ForegroundColor Cyan
        Write-Host "`n[*] Starting local Next.js frontend..." -ForegroundColor Yellow
        
        # Start the frontend
        cd frontend
        if (-not (Test-Path "node_modules")) {
            Write-Host "[*] Installing frontend dependencies (npm install)..." -ForegroundColor Yellow
            npm install
        }
        
        Write-Host "[*] Launching frontend dev server at http://localhost:3000..." -ForegroundColor Green
        Start-Process "http://localhost:3000"
        Start-Process "http://localhost:8000/docs"
        npm run dev
    } else {
        Write-Host "[!] Docker Compose failed to start the stack." -ForegroundColor Red
    }
}

function Start-LocalStack {
    Show-Header
    if (-not (Check-Docker)) { return }
    
    Write-Host "[*] Starting infrastructure containers (Postgres, Redis, RabbitMQ)..." -ForegroundColor Yellow
    docker compose up postgres redis rabbitmq -d
    
    # Wait for database to be healthy
    Write-Host "[*] Waiting for DB to boot..." -ForegroundColor Yellow
    Start-Sleep -Seconds 5
    
    if (-not (Check-Venv)) { return }
    
    Write-Host "[*] Ensuring Python dependencies are installed..." -ForegroundColor Yellow
    & .\.venv\Scripts\pip install -r requirements.txt
    
    Write-Host "[*] Running database migrations locally..." -ForegroundColor Yellow
    & .\.venv\Scripts\alembic upgrade head
    
    Write-Host "[*] Seeding local database..." -ForegroundColor Yellow
    & .\.venv\Scripts\python scripts/seed.py
    
    Write-Host "`n[*] Starting Services in separate windows..." -ForegroundColor Yellow
    
    # Start FastAPI
    Write-Host "  ► Spinning up FastAPI Backend on Port 8000..." -ForegroundColor Cyan
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle='LexGuard FastAPI Backend'; cd '$PWD'; .\.venv\Scripts\Activate; uvicorn app.main:app --reload --port 8000"
    
    # Start Celery Worker
    Write-Host "  ► Spinning up Celery Worker..." -ForegroundColor Cyan
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle='LexGuard Celery Worker'; cd '$PWD'; .\.venv\Scripts\Activate; celery -A app.workers.celery_app worker --loglevel=info --concurrency=2 --queues=lexguard_documents"
    
    # Start Next.js Frontend
    Write-Host "  ► Spinning up Next.js Frontend on Port 3000..." -ForegroundColor Cyan
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle='LexGuard Frontend'; cd '$PWD\frontend'; npm install; npm run dev"
    
    Write-Host "`n=========================================================" -ForegroundColor Cyan
    Write-Host "  ALL LOCAL SERVICES INITIATED!                          " -ForegroundColor Green -Bold
    Write-Host "=========================================================" -ForegroundColor Cyan
    Write-Host "  Check the newly opened PowerShell windows for outputs.  " -ForegroundColor Gray
    Write-Host "  ► Next.js Frontend:   http://localhost:3000" -ForegroundColor White
    Write-Host "  ► FastAPI Swagger:    http://localhost:8000/docs" -ForegroundColor White
    Write-Host "  ► RabbitMQ Console:   http://localhost:15672" -ForegroundColor White
    Write-Host "=========================================================" -ForegroundColor Cyan
    
    Start-Sleep -Seconds 3
    Start-Process "http://localhost:3000"
    Start-Process "http://localhost:8000/docs"
}

function Run-Migrations {
    Show-Header
    Write-Host "[*] Running Alembic Upgrade Head..." -ForegroundColor Yellow
    if (Test-Path ".\.venv") {
        & .\.venv\Scripts\alembic upgrade head
    } else {
        docker compose exec fastapi alembic upgrade head
    }
}

function Seed-Data {
    Show-Header
    Write-Host "[*] Seeding Demo Data..." -ForegroundColor Yellow
    if (Test-Path ".\.venv") {
        & .\.venv\Scripts\python scripts/seed.py
    } else {
        docker compose exec fastapi python scripts/seed.py
    }
}

function Stop-Stack {
    Show-Header
    Write-Host "[*] Stopping and tearing down all Docker containers..." -ForegroundColor Yellow
    docker compose down
    Write-Host "[+] All containers stopped successfully." -ForegroundColor Green
    Start-Sleep -Seconds 2
}

# Main CLI Loop
do {
    Show-Header
    Write-Host "Select an option to manage LexGuard:" -ForegroundColor Gray
    Write-Host " [1] Start Full Stack via Docker (Recommended)" -ForegroundColor Green -Bold
    Write-Host " [2] Start Local Dev (Docker only for DB/Redis/MQ, local Python/Node.js)" -ForegroundColor Yellow -Bold
    Write-Host " [3] Run Database Migrations (Alembic)" -ForegroundColor Cyan
    Write-Host " [4] Seed Demo Database" -ForegroundColor Cyan
    Write-Host " [5] Install/Update Dependencies (Pip & Npm)" -ForegroundColor Magenta
    Write-Host " [6] Stop Services & Clean Containers" -ForegroundColor Red
    Write-Host " [7] Exit Stack Manager" -ForegroundColor White
    Write-Host ""
    
    $choice = Read-Host "Enter option number [1-7]"
    
    switch ($choice) {
        "1" { Start-DockerStack }
        "2" { Start-LocalStack }
        "3" { Run-Migrations; Read-Host "`nPress Enter to return to menu..." }
        "4" { Seed-Data; Read-Host "`nPress Enter to return to menu..." }
        "5" {
            Show-Header
            Check-Venv
            Write-Host "[*] Updating Python requirements..." -ForegroundColor Yellow
            & .\.venv\Scripts\pip install -r requirements.txt
            Write-Host "[*] Installing frontend dependencies..." -ForegroundColor Yellow
            cd frontend; npm install; cd ..
            Write-Host "[+] Dependencies updated!" -ForegroundColor Green
            Read-Host "`nPress Enter to return to menu..."
        }
        "6" { Stop-Stack; Read-Host "`nPress Enter to return to menu..." }
        "7" { Write-Host "`nGoodbye!" -ForegroundColor Yellow; break }
        default { Write-Host "Invalid option, please try again." -ForegroundColor Red; Start-Sleep -Seconds 1 }
    }
} while ($choice -ne "7")
