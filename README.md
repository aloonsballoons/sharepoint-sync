# SharePoint Sync Pipeline

A comprehensive system for extracting, processing, and synchronizing documents from SharePoint sites with real-time webhook support, OCR capabilities, and database integration.

## 🚀 Features

- **Real-time Synchronization**: Webhook-based notifications for instant document updates
- **Multi-format Support**: Extract content from DOCX, XLSX, PPTX, PDF, MSG, ZIP, and legacy Office formats
- **OCR Integration**: Azure Document Intelligence and Mistral OCR for image-based documents
- **Database Integration**: Automatic table creation and data population with PostgreSQL
- **Rate Limiting**: Built-in rate limiting and monitoring for API calls
- **Docker Support**: Complete containerization with Docker Compose
- **Production Ready**: Comprehensive deployment guides for DigitalOcean and other platforms
- **Security**: Secure authentication with Azure App Registration and environment-based configuration

## 📋 Table of Contents

- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Usage](#usage)
- [Production Deployment](#production-deployment)
- [API Reference](#api-reference)
- [Development](#development)
- [Monitoring](#monitoring)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)

## 🏗️ Architecture

The system consists of several key components:

### Core Components

1. **Data Ingestion Pipeline** (`src/data_ingestion_pipeline.py`)
   - Extracts content from SharePoint sites
   - Creates database tables automatically
   - Populates tables with extracted data

2. **Content Extractor** (`src/extractors/content_extractor.py`)
   - Strategy pattern for file type-specific extraction
   - Universal enhancement pipeline for content quality
   - OCR fallback for garbled content

3. **Webhook Server** (`webhook/webhook_server.py`)
   - Receives real-time notifications from Microsoft Graph
   - Processes document change events
   - Triggers incremental synchronization

4. **Subscription Management** (`webhook/subscription_renewal.py`)
   - Automatically renews webhook subscriptions
   - Maintains active connections to Microsoft Graph
   - Runs as a separate service in production

5. **Document Processor** (`webhook/document_processor.py`)
   - Processes incoming document change notifications
   - Triggers incremental document extraction
   - Handles document updates, creates, and deletes

### File Extractors

- **DOCX Extractor**: Native Word document processing
- **XLSX Extractor**: Excel spreadsheet extraction
- **PPTX Extractor**: PowerPoint presentation content
- **PDF Extractor**: PDF text and metadata extraction
- **MSG Extractor**: Outlook message processing
- **ZIP Extractor**: Archive file handling with recursive extraction
- **Legacy Office Extractor**: Graph API conversion for older formats

### OCR Workers

- **Azure Document Intelligence**: Cloud-based OCR service
- **Mistral OCR**: Alternative OCR provider with advanced capabilities
- **OCR Caching**: Content-based caching to reduce API calls (configurable via `OCR_CACHE_DIR`)

## 🚀 Quick Start

### Prerequisites

- Python 3.10+
- PostgreSQL database
- Azure App Registration
- Docker (optional, for containerized deployment)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/Inlogic-Engineering-Team/Sharepoint-sync-pipeline.git
   cd sharepoint-sync-pipeline
   ```

2. **Create virtual environment**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment**
   ```bash
   cp env.example .env
   # Edit .env with your configuration
   ```

5. **Configure sites**
   ```bash
   cp config/sites_config_example.json config/sites_config.json
   # Edit config/sites_config.json with your SharePoint sites
   ```

### Basic Usage

1. **Run data ingestion**
   ```bash
   python src/data_ingestion_pipeline.py
   ```

2. **Start webhook server** (for real-time sync)
   ```bash
   python webhook/webhook_server.py
   ```

3. **Setup webhook subscriptions**
   ```bash
   ACTION=create python webhook/create_subscription.py
   ```

## ⚙️ Configuration

### Environment Variables

Copy `env.example` to `.env` and configure:

```env
# Azure App Registration
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_ID=your-client-id
AZURE_CLIENT_SECRET=your-client-secret

# Database
DATABASE_URL=postgresql://user:pass@host:port/dbname

# Webhook Configuration
# Single source of truth for your domain used by Caddy and the app
WEBHOOK_DOMAIN=yourdomain.com

# OCR Configuration
OCR_TYPE=azure
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://your-region.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=your-document-intelligence-key

# Optional: Mistral OCR (alternative to Azure)
MISTRAL_API_KEY=your-mistral-api-key

# Application Settings
LOG_LEVEL=INFO

# Subscription Renewal Settings
RENEWAL_CHECK_HOURS=6
RENEWAL_DAYS_BEFORE_EXPIRY=7

# Optional: OCR Cache Configuration
# OCR_CACHE_DIR=/tmp/ocr_cache
```

### Sites Configuration

Configure your SharePoint sites in `config/sites_config.json`:

```json
{
  "sites": [
    {
      "url": "https://your-tenant.sharepoint.com/sites/YourSite",
      "paths": ["/"],
      "name": "Your Site Name",
      "description": "Description of your SharePoint site",
      "table_config": {
        "target_table": "your_documents_table",
        "auto_create": true,
        "description": "All documents from your SharePoint site"
      }
    }
  ],
  "output_settings": {
    "export_json": true,
    "export_csv": true,
    "output_dir": "outputs/your_site_extraction"
  },
  "sync_settings": {
    "enable_webhooks": true
  }
}
```

## 📖 Usage

### Data Ingestion Pipeline

Extract all documents from configured SharePoint sites:

```bash
# Basic extraction
python src/data_ingestion_pipeline.py

# Verbose logging
python src/data_ingestion_pipeline.py --verbose

# Dry run (extraction only, no database operations)
python src/data_ingestion_pipeline.py --dry-run

# Custom output file
python src/data_ingestion_pipeline.py --output-file custom_output.json
```

### Webhook Server

Start the webhook server for real-time synchronization:

```bash
# Start webhook server
python webhook/webhook_server.py --host 0.0.0.0 --port 8000

# With custom configuration
python webhook/webhook_server.py --host localhost --port 8080
```

### Subscription Management

Manage webhook subscriptions:

```bash
# Create subscriptions
ACTION=create python webhook/create_subscription.py

# List active subscriptions
ACTION=list python webhook/create_subscription.py

# Renew subscriptions
ACTION=renew python webhook/create_subscription.py
```

### Subscription Renewal Service

Run the automatic renewal service:

```bash
# One-time renewal check
python webhook/subscription_renewal.py

# Continuous monitoring (production)
python webhook/subscription_renewal.py --continuous
```

## 🌐 Production Deployment

The system supports two deployment methods: automated deployment script or manual Docker Compose setup.

### Deployment Options

#### Option 1: Automated Deployment Script (Recommended for DigitalOcean)

The `deploy.sh` script automates the entire deployment process on a fresh Ubuntu server:

**Features:**
- Automatic Docker and Docker Compose installation
- System configuration and security setup
- Firewall configuration
- Application deployment and initialization
- Monitoring and backup scripts

**Usage:**
```bash
# Clone the repository
git clone https://github.com/Inlogic-Engineering-Team/Sharepoint-sync-pipeline.git
cd sharepoint-sync-pipeline

# Prepare your .env file
cp env.example .env
# Edit .env with your configuration

# Run deployment script (as root/sudo)
sudo ./deploy.sh
```

The script will prompt you for:
- Domain name for the webhook endpoint
- Confirmation before proceeding

**What it does:**
1. Installs Docker and Docker Compose
2. Configures firewall (SSH, HTTP, HTTPS)
3. Creates application user (`sharepoint-sync`)
4. Sets up directories and permissions
5. Copies application files to `/opt/sharepoint-sync`
6. Builds and starts Docker containers
7. Initializes webhook subscriptions
8. Sets up monitoring and backup scripts

**See also:** `PRODUCTION_DEPLOYMENT.md` for detailed production deployment guide

#### Option 2: Manual Docker Compose Deployment

For servers already configured with Docker:

**Prerequisites:**
- Docker and Docker Compose installed
- Domain name pointing to your server
- Azure App Registration configured
- PostgreSQL database accessible

**Quick Deployment:**

1. **Clone and Configure**
   ```bash
   git clone https://github.com/Inlogic-Engineering-Team/Sharepoint-sync-pipeline.git
   cd sharepoint-sync-pipeline
   
   # Configure environment
   cp env.example .env
   # Edit .env with your configuration (set WEBHOOK_DOMAIN)
   ```

2. **Start Services**
   ```bash
   docker-compose up -d
   ```

3. **Initialize Application**
   ```bash
   docker-compose exec webhook-server bash -c "ACTION=create python webhook/create_subscription.py"
   docker-compose exec webhook-server python webhook/initialize_delta.py
   ```

### Docker Services

The `docker-compose.yml` includes three services:

- **webhook-server**: Main webhook server and API (port 8000 internally)
- **subscription-renewal**: Automatic subscription renewal service
- **caddy**: Reverse proxy with automatic SSL certificates (ports 80/443)

**Caddy Configuration:**
- Automatically provisions SSL certificates via Let's Encrypt
- Routes HTTPS traffic to the webhook server
- Uses `Caddyfile` for configuration (required for deployment)
- Reads `WEBHOOK_DOMAIN` from `.env` file

### Production Configuration

For production deployments, ensure your `.env` file includes:

```env
# Azure credentials
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_ID=your-client-id
AZURE_CLIENT_SECRET=your-client-secret

# Database connection
DATABASE_URL=postgresql://user:pass@host:port/dbname

# Webhook domain (used by Caddy)
WEBHOOK_DOMAIN=yourdomain.com

# Production settings
LOG_LEVEL=INFO

# Subscription renewal settings
RENEWAL_CHECK_HOURS=6
RENEWAL_DAYS_BEFORE_EXPIRY=7
```

### Monitoring and Maintenance

```bash
# Check service status
docker-compose ps

# View logs
docker-compose logs -f webhook-server
docker-compose logs -f subscription-renewal
docker-compose logs -f caddy

# Restart services
docker-compose restart

# Update and redeploy
cd /opt/sharepoint-sync  # or your deployment directory
docker-compose pull
docker-compose up -d --build

# Check health endpoint
curl https://yourdomain.com/health
```

### Additional Documentation

- **`PRODUCTION_DEPLOYMENT.md`**: Detailed production deployment guide with Nginx configuration
- **`deploy.sh`**: Automated deployment script for DigitalOcean and similar platforms

## 🔧 API Reference

### Webhook Endpoints

- `POST /webhook` - Receive Microsoft Graph notifications (expects Graph notification format)
- `GET /health` - Health check endpoint (returns JSON with service status)

### Data Ingestion Pipeline

```python
from src.data_ingestion_pipeline import DataIngestionPipeline

# Initialize pipeline
pipeline = DataIngestionPipeline('config/sites_config.json')

# Run extraction
results = pipeline.run()

# Access results
print(f"Extracted {results['total_documents']} documents")
print(f"Created {results['tables_created']} database tables")
```

### Content Extractor

```python
from src.extractors.content_extractor import ContentExtractor

# Initialize extractor (config is optional, needed for OCR)
extractor = ContentExtractor(config=config, access_token=token)

# Extract content from file bytes
file_content = b"...your file bytes..."
content = extractor.get_content_by_type(
    file_content=file_content,
    content_type="application/pdf",
    file_extension="pdf",
    file_path="document.pdf",
    site_id="site-id",
    item_id="item-id"
)
print(f"Extracted text: {content[:100]}...")
```

## 🧪 Development

### Running Tests

```bash
# Install dependencies (tests use the same requirements.txt)
pip install -r requirements.txt

# Run all tests
pytest

# Run specific test file
pytest tests/test_extractors.py

# Run with coverage
pytest --cov=src tests/
```

### Code Structure

```
src/
├── auth/                 # Authentication modules
├── database/            # Database operations
├── extractors/          # Content extraction strategies
│   └── strategies/      # File type-specific extractors
├── ocr/                 # OCR workers and factory
└── utils/               # Utility functions

webhook/
├── webhook_server.py    # Main webhook server
├── notification_handler.py  # Process notifications
├── document_processor.py    # Document processing logic
├── subscription_renewal.py  # Auto-renewal service
├── create_subscription.py  # Subscription management
└── initialize_delta.py     # Delta token initialization

tests/                   # Test suite
config/                  # Configuration files
```

### Adding New File Extractors

1. Create a new extractor class in `src/extractors/strategies/`
2. Inherit from `BaseFileExtractor`
3. Implement required methods
4. Register in `ContentExtractor.__init__()`

Example:

```python
class CustomExtractor(BaseFileExtractor):
    def get_supported_extensions(self):
        return ['.custom']
    
    def get_priority(self):
        return 1
    
    def extract_content(self, file_path, **kwargs):
        # Implementation here
        return {
            'text': extracted_text,
            'metadata': metadata
        }
```

## 📊 Monitoring

### Health Checks

The webhook server provides health check endpoints:

```bash
# Check service health
curl https://your-domain.com/health

# Response
{
  "status": "healthy",
  "timestamp": "2024-01-01T12:00:00Z",
  "services": {
    "webhook": "running",
    "database": "connected"
  }
}
```

### Logging

Logs are written to:
- Console output (INFO level by default)
- `data_ingestion.log` - Pipeline execution logs
- Docker logs (when containerized, JSON format with rotation)
- Log level controlled via `LOG_LEVEL` environment variable (DEBUG, INFO, WARNING, ERROR)

### Metrics

Monitor key metrics:
- Webhook notifications received
- Documents processed
- Processing time
- Active subscriptions
- Error rates

## 🔒 Security

### Authentication

- Azure App Registration with client credentials
- Secure token storage and rotation
- Environment-based configuration

### Network Security

- HTTPS/TLS for all communications
- Firewall configuration
- Rate limiting and monitoring

### Data Protection

- Sensitive data excluded from git
- Secure environment variable handling
- Database connection encryption

## 🐛 Troubleshooting

### Common Issues

1. **Authentication Errors**
   ```bash
   # Verify Azure credentials
   python -c "from src.auth.graph_auth import GraphAuthenticator; print('Auth OK')"
   ```

2. **Database Connection Issues**
   ```bash
   # Test database connection
   python -c "import psycopg2; conn = psycopg2.connect('$DATABASE_URL'); print('DB OK')"
   ```

3. **Webhook Not Receiving Notifications**
   ```bash
   # Check subscription status
   ACTION=list python webhook/create_subscription.py
   
   # Or in Docker:
   docker-compose exec webhook-server bash -c "ACTION=list python webhook/create_subscription.py"
   
   # Test webhook endpoint
   curl -X POST https://yourdomain.com/webhook -H "Content-Type: application/json" -d '{"test": "message"}'
   
   # Check Caddy is routing correctly
   docker-compose logs caddy
   ```

### Debug Mode

Enable debug logging:

```bash
export LOG_LEVEL=DEBUG
python src/data_ingestion_pipeline.py --verbose
```

### Log Files

Check log files for detailed error information:
- `data_ingestion.log` - Pipeline execution logs
- Docker logs: `docker-compose logs webhook-server`
- Docker logs (all services): `docker-compose logs`
- Caddy logs: `docker-compose logs caddy`

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Development Guidelines

- Follow PEP 8 style guidelines
- Add tests for new features
- Update documentation
- Ensure all tests pass

## 🆘 Support

- **Documentation**: Check the deployment guides in the repository
- **Issues**: Report bugs and request features via GitHub Issues
- **Discussions**: Use GitHub Discussions for questions and community support

## 🙏 Acknowledgments

- Microsoft Graph API for SharePoint integration
- Azure Document Intelligence for OCR capabilities
- Mistral AI for advanced OCR processing
- The open-source community for various Python libraries

---

**Made with ❤️ by Alina**
