# OCR Module

This module provides a unified interface for Optical Character Recognition (OCR) services. It supports multiple OCR providers and can be easily extended to add new ones.

## Structure

```
src/ocr/
├── __init__.py              # Module exports
├── README.md                # This documentation
├── base_worker.py           # Abstract base class for OCR workers
├── factory.py               # OCR factory for creating workers
└── workers/                 # OCR worker implementations
    ├── __init__.py          # Workers package exports
    ├── mistral_worker.py    # Mistral OCR implementation
    └── azure_worker.py      # Azure Document Intelligence implementation
```

## Available OCR Workers

### 1. Mistral OCR Worker
- **Class**: `MistralOCRWorker`
- **Service**: Mistral AI OCR API
- **Configuration**: Requires `MISTRAL_API_KEY`
- **Features**: 
  - High-quality structured output detection
  - Structured JSON output with metadata

### 2. Azure Document Intelligence Worker
- **Class**: `AzureOCRWorker`
- **Service**: Azure Cognitive Services Document Intelligence
- **Configuration**: Requires `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` and `AZURE_DOCUMENT_INTELLIGENCE_KEY`
- **Features**:
  - Async processing with polling
  - Paragraph and line structure preservation
  - High accuracy text extraction

## Usage

### Basic Usage

```python
from src.ocr import OCRFactory

# Create OCR worker (automatically selects best available)
worker = OCRFactory.get_best_available_worker()

# Extract text from file
with open('document.pdf', 'rb') as f:
    content = f.read()

text = worker.extract_text(content, Path('document.pdf'))
print(text)
```

### Specific Worker Creation

```python
from src.ocr import OCRFactory

# Create specific worker type
config = {
    'azure_document_intelligence_endpoint': 'https://your-endpoint.com/',
    'azure_document_intelligence_key': 'your-key-here'
}

worker = OCRFactory.create_ocr_worker('azure', config)
if worker and worker.is_available():
    text = worker.extract_text(file_content, file_path)
```

### Configuration-based Selection

```python
from src.ocr import OCRFactory

# OCR type can be set via environment variable OCR_TYPE or config
config = {
    'ocr_type': 'azure',  # or 'mistral'
    'azure_document_intelligence_endpoint': '...',
    'azure_document_intelligence_key': '...',
    'mistral_api_key': '...'
}

worker = OCRFactory.get_best_available_worker(config)
```

## Configuration

### Environment Variables

```bash
# OCR Type Selection
OCR_TYPE=azure  # or 'mistral'

# Mistral OCR
MISTRAL_API_KEY=your_mistral_key_here

# Azure Document Intelligence
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://your-service.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=your_azure_key_here
```

### Configuration Dictionary

```python
config = {
    # OCR provider selection
    'ocr_type': 'azure',  # 'azure', 'mistral', or None for auto-selection
    
    # Mistral configuration
    'mistral_api_key': 'your_key',
    
    # Azure configuration
    'azure_document_intelligence_endpoint': 'https://...',
    'azure_document_intelligence_key': 'your_key',
    'api_version': '2023-07-31',
    'timeout': 60,
    'max_retries': 3
}
```

## Adding New OCR Workers

### 1. Create Worker Class

Create a new file in `src/ocr/workers/` (e.g., `new_worker.py`):

```python
from ..base_worker import BaseOCRWorker
from pathlib import Path
from typing import Optional

class NewOCRWorker(BaseOCRWorker):
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        # Initialize your OCR service
    
    def extract_text(self, file_content: bytes, file_path: Optional[Path] = None) -> str:
        # Implement OCR extraction logic
        pass
    
    def is_available(self) -> bool:
        # Check if worker is properly configured
        return bool(self.api_key)  # or your availability check
    
    def get_name(self) -> str:
        return "Your OCR Service Name"
```

### 2. Register Worker

Add to `src/ocr/factory.py`:

```python
from .workers.new_worker import NewOCRWorker

class OCRFactory:
    _workers: Dict[str, Type[BaseOCRWorker]] = {
        'mistral': MistralOCRWorker,
        'azure': AzureOCRWorker,
        'new_service': NewOCRWorker,  # Add your worker
    }
    
    @classmethod
    def _create_new_service_worker(cls, config: Dict[str, Any]) -> Optional[NewOCRWorker]:
        # Add factory method for your worker
        pass
```

### 3. Update Workers Package

Add to `src/ocr/workers/__init__.py`:

```python
from .new_worker import NewOCRWorker

__all__ = ['MistralOCRWorker', 'AzureOCRWorker', 'NewOCRWorker']
```

## Error Handling

All OCR workers handle errors gracefully:

- **Network errors**: Retry with exponential backoff
- **Authentication errors**: Clear error messages
- **Timeout errors**: Configurable timeout settings
- **Invalid content**: Return empty string with warning logs


## Performance Considerations

- **Azure Document Intelligence**: Better for complex documents, slower processing
- **Mistral OCR**: Faster processing, good for simple documents
- **Concurrent processing**: Workers are thread-safe

## Troubleshooting

### Common Issues

1. **No OCR workers available**
   - Check environment variables are set
   - Verify API keys are valid
   - Check network connectivity

2. **Poor OCR quality**
   - Try different OCR provider
   - Check input document quality

3. **Timeout errors**
   - Increase timeout configuration
   - Check document size limits
   - Verify service availability

### Debug Logging

Enable debug logging to see detailed OCR processing:

```python
import logging
logging.getLogger('src.ocr').setLevel(logging.DEBUG)
```