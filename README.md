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
- [Deployment](#deployment)
- [API Reference](#api-reference)
- [Development](#development)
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
   python webhook/setup_webhook.py create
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
WEBHOOK_NOTIFICATION_URL=https://your-domain.com/webhook

# OCR Configuration
OCR_TYPE=azure
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://your-region.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=your-key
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
python webhook/setup_webhook.py create

# List active subscriptions
python webhook/setup_webhook.py list

# Renew subscriptions
python webhook/setup_webhook.py renew

# Delete subscriptions
python webhook/setup_webhook.py delete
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

### Docker Deployment

The recommended way to deploy the SharePoint Sync Pipeline is using Docker Compose, which provides:

- **Containerized Services**: Isolated and consistent environments
- **Automatic SSL**: Caddy reverse proxy with Let's Encrypt certificates
- **Service Orchestration**: Coordinated startup and health checks
- **Easy Scaling**: Simple horizontal scaling with multiple containers

#### Prerequisites

- Docker and Docker Compose installed
- Domain name pointing to your server
- Azure App Registration configured
- PostgreSQL database accessible

#### Quick Deployment

1. **Clone and Configure**
   ```bash
   git clone https://github.com/Inlogic-Engineering-Team/Sharepoint-sync-pipeline.git
   cd sharepoint-sync-pipeline
   
   # Configure environment
   cp env.example .env
   # Edit .env with your configuration
   ```

2. **Start Services**
   ```bash
   docker-compose up -d
   ```

3. **Initialize Application**
   ```bash
   docker-compose exec webhook-server python webhook/setup_webhook.py create
   docker-compose exec webhook-server python webhook/initialize_delta.py
   ```

#### Services Included

- **webhook-server**: Main webhook server and API
- **subscription-renewal**: Automatic subscription renewal service  
- **caddy**: Reverse proxy with automatic SSL certificates

#### Production Configuration

For production deployments, ensure your `.env` file includes:

```env
# Production settings
PYTHON_ENV=production
LOG_LEVEL=INFO

# Webhook URL with your domain
WEBHOOK_NOTIFICATION_URL=https://your-domain.com/webhook

# Database connection
DATABASE_URL=postgresql://user:pass@host:port/dbname
```

#### Monitoring and Maintenance

```bash
# Check service status
docker-compose ps

# View logs
docker-compose logs -f webhook-server

# Restart services
docker-compose restart

# Update and redeploy
docker-compose pull
docker-compose up -d
```

## 🔧 API Reference

### Webhook Endpoints

- `POST /webhook` - Receive Microsoft Graph notifications
- `GET /health` - Health check endpoint
- `GET /subscriptions` - List active subscriptions
- `POST /subscriptions` - Create new subscriptions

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

# Initialize extractor
extractor = ContentExtractor(access_token=token)

# Extract content from file
content = extractor.extract_content(file_path, file_type)
print(f"Extracted text: {content['text'][:100]}...")
```

## 🧪 Development

### Running Tests

```bash
# Install test dependencies
pip install -r requirements-test.txt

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
├── subscription_renewal.py  # Auto-renewal service
└── setup_webhook.py     # Subscription management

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
- Console output (INFO level)
- `logs/sharepoint-sync.log` (all levels)
- Docker logs (when containerized)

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
   python webhook/setup_webhook.py list
   
   # Test webhook endpoint
   curl -X POST https://your-domain.com/webhook -d '{"test": "message"}'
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
- `logs/sharepoint-sync.log` - Application logs
- Docker logs: `docker-compose logs webhook-server`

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
