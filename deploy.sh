#!/bin/bash

# SharePoint Sync System - DigitalOcean Docker Deployment Script
# This script automates the deployment process for DigitalOcean Droplets

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
APP_NAME="sharepoint-sync"
APP_DIR="/opt/sharepoint-sync"
DOCKER_COMPOSE_VERSION="2.21.0"

# Functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

check_requirements() {
    log_step "Checking system requirements..."
    
    # Check if running as root
    if [ "$EUID" -ne 0 ]; then
        log_error "Please run this script as root (use sudo)"
        exit 1
    fi
    
    # Check Ubuntu version
    if ! grep -q "Ubuntu" /etc/os-release; then
        log_warn "This script is designed for Ubuntu. Proceed with caution on other distributions."
    fi
    
    log_info "✓ System requirements verified"
}

update_system() {
    log_step "Updating system packages..."
    
    apt-get update
    apt-get upgrade -y
    apt-get install -y curl wget git unzip software-properties-common apt-transport-https ca-certificates gnupg lsb-release
    
    log_info "✓ System updated"
}

install_docker() {
    log_step "Installing Docker..."
    
    # Remove old Docker installations
    apt-get remove -y docker docker-engine docker.io containerd runc 2>/dev/null || true
    
    # Add Docker's official GPG key
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
    
    # Add Docker repository
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
    
    # Install Docker
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    
    # Start and enable Docker
    systemctl start docker
    systemctl enable docker
    
    # Add current user to docker group if not root
    if [ -n "$SUDO_USER" ]; then
        usermod -aG docker $SUDO_USER
        log_info "Added $SUDO_USER to docker group. Please logout and login again for changes to take effect."
    fi
    
    log_info "✓ Docker installed and configured"
}

setup_firewall() {
    log_step "Configuring firewall..."
    
    # Install ufw if not present
    apt-get install -y ufw
    
    # Reset firewall rules
    ufw --force reset
    
    # Set default policies
    ufw default deny incoming
    ufw default allow outgoing
    
    # Allow SSH (current connection)
    ufw allow OpenSSH
    
    # Allow HTTP and HTTPS
    ufw allow 80/tcp
    ufw allow 443/tcp
    
    # Enable firewall
    ufw --force enable
    
    log_info "✓ Firewall configured (SSH, HTTP, HTTPS allowed)"
}

create_app_user() {
    log_step "Creating application user..."
    
    # Create sharepoint-sync user if it doesn't exist
    if ! id "sharepoint-sync" &>/dev/null; then
        useradd -m -s /bin/bash sharepoint-sync
        usermod -aG docker sharepoint-sync
        log_info "Created user 'sharepoint-sync'"
    else
        usermod -aG docker sharepoint-sync
        log_info "User 'sharepoint-sync' already exists, added to docker group"
    fi
}

setup_directories() {
    log_step "Setting up application directories..."
    
    # Create application directory structure
    mkdir -p $APP_DIR/{data/webhook,logs,config}
    
    # Set ownership
    chown -R sharepoint-sync:sharepoint-sync $APP_DIR
    
    log_info "✓ Application directories created"
}

prompt_for_domain() {
    echo ""
    log_step "Domain Configuration"
    echo "Please enter your domain name for the SharePoint webhook endpoint."
    echo "This should be a domain you own and have DNS control over."
    echo ""
    read -p "Enter your domain (e.g., webhook.yourdomain.com): " DOMAIN_NAME
    
    if [ -z "$DOMAIN_NAME" ]; then
        log_error "Domain name is required"
        exit 1
    fi
    
    log_info "Using domain: $DOMAIN_NAME"
}

create_env_file() {
    log_step "Creating environment configuration..."
    
    # Check if .env file exists in current directory
    if [ -f .env ]; then
        log_info "Found existing .env file, copying to deployment directory..."
        cp .env $APP_DIR/.env
        
        # Update webhook URL with provided domain if placeholder exists
        if grep -q "DOMAIN_PLACEHOLDER" $APP_DIR/.env; then
            sed -i "s/DOMAIN_PLACEHOLDER/$DOMAIN_NAME/g" $APP_DIR/.env
            log_info "Updated webhook URL with domain: $DOMAIN_NAME"
        fi
        
        # Set proper permissions
        chown sharepoint-sync:sharepoint-sync $APP_DIR/.env
        chmod 600 $APP_DIR/.env
        
        log_info "✓ Environment configuration ready"
    else
        log_error "No .env file found in current directory!"
        log_error "Please create a .env file with your configuration before running this script."
        log_error "You can copy env.example to .env and edit it with your values."
        exit 1
    fi
}

# Caddy configuration removed - not being used in current deployment

copy_application_files() {
    log_step "Copying application files..."
    
    # Check if we're in the sharepoint sync directory
    if [ ! -f "docker-compose.yml" ] || [ ! -d "webhook" ]; then
        log_error "Please run this script from the SharePoint sync project directory"
        log_error "The script needs access to docker-compose.yml and application files"
        exit 1
    fi
    
    # Copy all necessary files
    cp -r . $APP_DIR/
    
    # Ensure the copied .env is used (if we created a template)
    if [ -f "$APP_DIR/.env.template" ]; then
        mv $APP_DIR/.env.template $APP_DIR/.env
    fi
    
    # Set ownership
    chown -R sharepoint-sync:sharepoint-sync $APP_DIR
    
    # Make scripts executable
    chmod +x $APP_DIR/*.sh 2>/dev/null || true
    
    log_info "✓ Application files copied"
}

build_docker_images() {
    log_step "Building Docker images..."
    
    cd $APP_DIR
    
    # Build the application image
    sudo -u sharepoint-sync docker compose build
    
    log_info "✓ Docker images built successfully"
}

setup_dns_verification() {
    log_step "DNS Verification"
    echo ""
    echo "Before starting the services, please ensure your DNS is configured:"
    echo ""
    echo "1. Add an A record pointing $DOMAIN_NAME to this server's IP address"
    echo "2. Server IP: $(curl -s ifconfig.me || curl -s ipinfo.io/ip)"
    echo "3. DNS Record: A $DOMAIN_NAME -> $(curl -s ifconfig.me || curl -s ipinfo.io/ip)"
    echo ""
    echo "You can verify DNS propagation with: dig $DOMAIN_NAME"
    echo ""
    read -p "Press Enter when DNS is configured and propagated..."
}

start_services() {
    log_step "Starting Docker services..."
    
    cd $APP_DIR
    
    # Start services
    sudo -u sharepoint-sync docker compose up -d
    
    # Wait for services to start
    log_info "Waiting for services to start..."
    sleep 10
    
    # Check service status
    if sudo -u sharepoint-sync docker compose ps | grep -q "Up"; then
        log_info "✓ Services started successfully"
    else
        log_error "Some services failed to start. Check logs with: docker compose logs"
        exit 1
    fi
}

verify_deployment() {
    log_step "Verifying deployment..."
    
    cd $APP_DIR
    
    # Check if containers are running
    log_info "Checking container status..."
    sudo -u sharepoint-sync docker compose ps
    
    # Test health endpoint (wait for SSL to be ready)
    log_info "Waiting for SSL certificate to be issued..."
    sleep 30
    
    # Test health endpoint
    if curl -f -s "https://$DOMAIN_NAME/health" >/dev/null; then
        log_info "✓ Health endpoint accessible"
    else
        log_warn "Health endpoint not yet accessible. SSL certificate may still be provisioning."
        log_info "Check logs with: docker compose logs caddy"
    fi
    
    log_info "✓ Deployment verification complete"
}

initialize_application() {
    log_step "Initializing application..."
    
    cd $APP_DIR
    
    # Check if .env has been properly configured
    if grep -q "your-tenant-id-here" .env; then
        log_warn "Please configure your .env file with actual Azure credentials before initializing"
        log_warn "Edit $APP_DIR/.env and then run: cd $APP_DIR && sudo -u sharepoint-sync docker compose restart"
        return
    fi
    
    # Wait for webhook server to be fully ready by checking health endpoint
    log_info "Waiting for webhook server to be ready..."
    MAX_RETRIES=30
    RETRY_COUNT=0
    
    while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
        if sudo -u sharepoint-sync docker compose exec webhook-server curl -f -s http://localhost:8000/health > /dev/null 2>&1; then
            log_info "Webhook server is ready!"
            break
        fi
        RETRY_COUNT=$((RETRY_COUNT + 1))
        log_info "Waiting for webhook server... (attempt $RETRY_COUNT/$MAX_RETRIES)"
        sleep 5
    done
    
    if [ $RETRY_COUNT -eq $MAX_RETRIES ]; then
        log_error "Webhook server failed to become ready. Check logs with: docker compose logs webhook-server"
        return 1
    fi
    
    # Database is already set up and running
    log_info "Database is already configured and running"
    
    # Create webhook subscriptions
    log_info "Creating webhook subscriptions..."
    if ! sudo -u sharepoint-sync docker compose exec webhook-server python webhook/create_subscription.py; then
        log_error "Failed to create subscriptions. Check logs for details."
        log_info "You can retry with: cd $APP_DIR && sudo -u sharepoint-sync docker compose exec webhook-server python webhook/create_subscription.py"
    else
        log_info "✓ Webhook subscriptions created successfully"
    fi
    
    # Initialize delta tokens
    log_info "Initializing delta tokens..."
    if [ -f "$APP_DIR/webhook/initialize_delta.py" ]; then
        if ! sudo -u sharepoint-sync docker compose exec webhook-server python webhook/initialize_delta.py; then
            log_warn "Failed to initialize delta tokens. This may be normal if no documents exist yet."
        else
            log_info "✓ Delta tokens initialized successfully"
        fi
    else
        log_info "Creating delta token initialization script..."
        cat > $APP_DIR/webhook/initialize_delta.py << 'EOF'
#!/usr/bin/env python3
"""Initialize delta tokens for configured SharePoint sites."""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from src.auth.graph_auth import GraphAuthenticator
from src.services.delta_sync_service import DeltaSyncService

def main():
    # Load environment variables
    load_dotenv()
    
    # Initialize services
    authenticator = GraphAuthenticator(
        tenant_id=os.getenv('AZURE_TENANT_ID'),
        client_id=os.getenv('AZURE_CLIENT_ID'),
        client_secret=os.getenv('AZURE_CLIENT_SECRET')
    )
    
    delta_service = DeltaSyncService(authenticator)
    
    # Initialize delta tokens for all configured sites
    print("Initializing delta tokens for all configured sites...")
    delta_service.initialize_all_sites()
    print("Delta token initialization complete!")

if __name__ == '__main__':
    main()
EOF
        chown sharepoint-sync:sharepoint-sync $APP_DIR/webhook/initialize_delta.py
        chmod +x $APP_DIR/webhook/initialize_delta.py
        
        # Try to run the newly created script
        if ! sudo -u sharepoint-sync docker compose exec webhook-server python webhook/initialize_delta.py; then
            log_warn "Delta token initialization can be run later when documents are available"
        fi
    fi
    
    log_info "✓ Application initialized"
}

setup_monitoring() {
    log_step "Setting up monitoring and maintenance..."
    
    # Create monitoring script
    cat > $APP_DIR/monitor.sh << 'EOF'
#!/bin/bash
echo "=== SharePoint Sync System Status ==="
echo "Date: $(date)"
echo ""

echo "=== Docker Container Status ==="
docker compose ps
echo ""

echo "=== Container Resource Usage ==="
docker stats --no-stream
echo ""

echo "=== Disk Usage ==="
df -h /
echo ""

echo "=== Memory Usage ==="
free -h
echo ""

echo "=== Recent Logs (Last 10 lines) ==="
echo "--- Webhook Server ---"
docker compose logs webhook-server --tail=10
EOF
    
    chmod +x $APP_DIR/monitor.sh
    chown sharepoint-sync:sharepoint-sync $APP_DIR/monitor.sh
    
    # Create backup script
    cat > $APP_DIR/backup.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/opt/sharepoint-sync/backups"
DATE=$(date +%Y%m%d_%H%M%S)

# Create backup directory
mkdir -p $BACKUP_DIR

# Backup Docker volumes
docker run --rm \
  -v sharepoint-sync_webhook-data:/data \
  -v $BACKUP_DIR:/backup \
  alpine tar czf /backup/webhook-data-$DATE.tar.gz -C /data .

# Backup configuration
tar czf $BACKUP_DIR/config-$DATE.tar.gz \
  /opt/sharepoint-sync/config \
  /opt/sharepoint-sync/.env \
  /opt/sharepoint-sync/docker-compose.yml

# Keep only last 7 days of backups
find $BACKUP_DIR -type f -mtime +7 -delete

echo "Backup completed: $DATE"
EOF
    
    chmod +x $APP_DIR/backup.sh
    chown sharepoint-sync:sharepoint-sync $APP_DIR/backup.sh
    
    # Add backup to crontab
    (sudo -u sharepoint-sync crontab -l 2>/dev/null; echo "0 2 * * * $APP_DIR/backup.sh") | sudo -u sharepoint-sync crontab -
    
    log_info "✓ Monitoring and backup configured"
}





print_summary() {
    echo ""
    echo "=========================================="
    echo "   SharePoint Sync Deployment Complete!"
    echo "=========================================="
    echo ""
    echo "🚀 Your SharePoint Sync system is now deployed!"
    echo ""
    echo "📋 Deployment Summary:"
    echo "   Domain: https://$DOMAIN_NAME"
    echo "   Webhook URL: https://$DOMAIN_NAME/webhook"
    echo "   Health Check: https://$DOMAIN_NAME/health"
    echo "   Application Directory: $APP_DIR"
    echo ""
    echo "🔧 Useful Commands:"
    echo "   View logs: cd $APP_DIR && docker compose logs -f"
    echo "   Restart services: cd $APP_DIR && docker compose restart"
    echo "   Check status: cd $APP_DIR && docker compose ps"
    echo "   Monitor system: $APP_DIR/monitor.sh"
    echo "   Manual backup: $APP_DIR/backup.sh"
    echo ""
    echo "📊 Webhook Management:"
    echo "   List subscriptions: cd $APP_DIR && docker compose exec webhook-server python webhook/create_subscription.py list"
    echo "   Renew subscriptions: cd $APP_DIR && docker compose exec webhook-server python webhook/subscription_renewal.py"
    echo ""
    echo "⚠️  Next Steps:"
    if grep -q "your-tenant-id-here" $APP_DIR/.env; then
        echo "   1. 🔴 IMPORTANT: Configure your Azure credentials in $APP_DIR/.env"
        echo "   2. Restart services: cd $APP_DIR && docker compose restart"
        echo "   3. Create webhook subscriptions: cd $APP_DIR && docker compose exec webhook-server python webhook/setup_webhook.py create"
    else
        echo "   1. ✅ Monitor logs for any issues"
        echo "   2. Test webhook functionality"
        echo "   3. Set up alerts for system monitoring"
    fi
    echo ""
    echo "📚 For troubleshooting, see: DIGITALOCEAN_DEPLOYMENT.md"
    echo ""
}

# Main execution
main() {
    echo "SharePoint Sync System - DigitalOcean Deployment"
    echo "==============================================="
    echo ""
    echo "This script will deploy the SharePoint Sync system on DigitalOcean using Docker."
    echo "The deployment includes:"
    echo "  • Docker with compose"
    echo "  • Firewall configuration"
    echo "  • Application deployment"
    echo "  • Monitoring setup"
    echo ""
    read -p "Continue with deployment? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Deployment cancelled."
        exit 0
    fi
    
    check_requirements
    prompt_for_domain
    update_system
    install_docker
    setup_firewall
    create_app_user
    setup_directories
    create_env_file
    copy_application_files
    build_docker_images
    setup_dns_verification
    start_services
    verify_deployment
    setup_monitoring
    initialize_application
    print_summary
}

# Run main function
main "$@"