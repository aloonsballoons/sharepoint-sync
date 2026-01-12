# Unit Tests for SharePoint Extraction Pipeline

This directory contains comprehensive unit tests for the SharePoint extraction pipeline. The tests cover all major functionality including authentication, content extraction, OCR processing, and utility functions.

## Test Structure

```
tests/
├── __init__.py                 # Test package initialization
├── conftest.py                 # Pytest configuration and shared fixtures
├── test_auth.py                # Authentication module tests
├── test_file_utils.py          # File utility tests
├── test_rate_limiter.py        # Rate limiting tests
├── test_graph_client.py        # Graph API client tests
├── test_ocr.py                 # OCR functionality tests
├── test_extractors.py          # Content extraction tests
├── test_utils.py               # Utility module tests
└── test_integration.py         # Integration tests
```

## Running Tests

### Prerequisites

Install test dependencies:
```bash
pip install -r requirements.txt
```

Note: Test dependencies (pytest, pytest-cov) are included in the main `requirements.txt` file.

### Basic Test Execution

Run all tests:
```bash
pytest
```

Run tests with verbose output:
```bash
pytest -v
```

Run specific test file:
```bash
pytest tests/test_auth.py
```

Run specific test class:
```bash
pytest tests/test_auth.py::TestGraphAuthenticator
```

Run specific test method:
```bash
pytest tests/test_auth.py::TestGraphAuthenticator::test_get_access_token_success
```

### Test Categories

Run tests by category:
```bash
# Unit tests only
pytest -m unit

# Integration tests only
pytest -m integration

# Authentication tests
pytest -m auth

# OCR tests
pytest -m ocr

# Content extraction tests
pytest -m extractors

# Utility tests
pytest -m utils
```

### Coverage Reports

Generate coverage report:
```bash
pytest --cov=src --cov-report=html --cov-report=term
```

View HTML coverage report:
```bash
open htmlcov/index.html
```

### Parallel Test Execution

Run tests in parallel (faster execution):
```bash
pytest -n auto
```

### Test Output Options

Run tests with detailed output:
```bash
pytest -v --tb=long
```

Run tests and stop on first failure:
```bash
pytest -x
```

Run tests and show local variables on failure:
```bash
pytest -l
```

## Test Configuration

### Environment Variables

Tests use mock environment variables defined in `conftest.py`. The following variables are automatically set for testing:

- `AZURE_CLIENT_ID=test_client_id`
- `AZURE_CLIENT_SECRET=test_client_secret`
- `AZURE_TENANT_ID=test_tenant_id`
- `MISTRAL_API_KEY=test_mistral_key`
- `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://test-endpoint.com/`
- `AZURE_DOCUMENT_INTELLIGENCE_KEY=test_azure_key`

### Fixtures

Common fixtures available in all tests:

- `temp_dir`: Temporary directory for test files
- `mock_config`: Mock configuration object
- `mock_azure_credentials`: Mock Azure credentials
- `mock_file_content`: Mock file content bytes
- `mock_json_data`: Mock JSON data
- `mock_extraction_result`: Mock extraction result
- `mock_site_info`: Mock SharePoint site information
- `mock_drive_info`: Mock SharePoint drive information
- `mock_graph_response`: Mock Graph API response
- `mock_requests_response`: Mock HTTP response
- `mock_ocr_response`: Mock OCR response
- `mock_rate_limit_config`: Mock rate limit configuration

## Test Coverage

The test suite covers:

### Authentication Module (`test_auth.py`)
- ✅ GraphAuthenticator initialization
- ✅ Access token retrieval and caching
- ✅ Token refresh functionality
- ✅ Authentication testing
- ✅ Error handling for network issues
- ✅ Authorization URL generation

### File Utilities (`test_file_utils.py`)
- ✅ Directory creation and management
- ✅ Filename generation with timestamps
- ✅ JSON file operations (save/load)
- ✅ Filename cleaning and validation
- ✅ File statistics generation
- ✅ File size formatting

### Rate Limiter (`test_rate_limiter.py`)
- ✅ Rate limit configuration
- ✅ Circuit breaker functionality
- ✅ Request throttling
- ✅ Error handling and retries
- ✅ Statistics tracking
- ✅ HTTP method support (GET, POST, PATCH, DELETE)

### Graph Client (`test_graph_client.py`)
- ✅ Client initialization and configuration
- ✅ Authentication header management
- ✅ CRUD operations (GET, POST, PATCH, DELETE)
- ✅ Webhook subscription management
- ✅ SharePoint site and drive operations
- ✅ Error handling and response processing
- ✅ Convenience functions

### OCR Module (`test_ocr.py`)
- ✅ Base OCR worker functionality
- ✅ Mistral OCR worker implementation
- ✅ Azure Document Intelligence worker
- ✅ OCR factory and worker selection
- ✅ Error handling and fallbacks
- ✅ Configuration validation

### Content Extractors (`test_extractors.py`)
- ✅ Base extractor functionality
- ✅ DOCX extractor implementation
- ✅ PDF extractor implementation
- ✅ Text extractor implementation
- ✅ Content enhancement pipeline
- ✅ Garbled content detection
- ✅ Strategy pattern implementation

### Utility Modules (`test_utils.py`)
- ✅ Custom exception classes
- ✅ OCR cache functionality
- ✅ Cached OCR worker wrapper
- ✅ Cache statistics and management
- ✅ Error handling

### Integration Tests (`test_integration.py`)
- ✅ End-to-end authentication flow
- ✅ Complete Graph client workflow
- ✅ Content extraction pipeline
- ✅ OCR integration
- ✅ Error handling across modules
- ✅ Performance and concurrency

## Writing New Tests

### Test Naming Convention

- Test files: `test_<module_name>.py`
- Test classes: `Test<ClassName>`
- Test methods: `test_<functionality>_<scenario>`

### Example Test Structure

```python
import pytest
from unittest.mock import Mock, patch

class TestNewFeature:
    """Test cases for NewFeature class."""
    
    def test_init_success(self):
        """Test successful initialization."""
        feature = NewFeature()
        assert feature is not None
    
    def test_functionality_success(self):
        """Test successful functionality."""
        feature = NewFeature()
        result = feature.doSomething()
        assert result == expected_value
    
    def test_functionality_error(self):
        """Test functionality with error."""
        feature = NewFeature()
        with pytest.raises(ValueError):
            feature.doSomething(invalid_input)
    
    @patch('module.external_dependency')
    def test_with_mock(self, mock_dependency):
        """Test with mocked external dependency."""
        mock_dependency.return_value = "mocked_result"
        feature = NewFeature()
        result = feature.doSomething()
        assert result == "expected_result"
```

### Best Practices

1. **Use descriptive test names** that explain what is being tested
2. **Test both success and failure scenarios**
3. **Use fixtures for common setup** instead of duplicating code
4. **Mock external dependencies** to ensure tests are isolated
5. **Test edge cases and error conditions**
6. **Keep tests focused** - one assertion per test when possible
7. **Use parametrized tests** for testing multiple inputs
8. **Clean up resources** in teardown methods when needed

### Async Testing

For async functions, use `pytest-asyncio`:

```python
@pytest.mark.asyncio
async def test_async_function():
    """Test async function."""
    result = await async_function()
    assert result == expected_value
```

## Continuous Integration

The test suite is designed to run in CI/CD environments:

- All tests use mocks and don't require external services
- Tests are deterministic and don't depend on external state
- Environment variables are mocked for consistent behavior
- Tests run in parallel for faster execution

## Troubleshooting

### Common Issues

1. **Import Errors**: Ensure the `src` directory is in the Python path
2. **Missing Dependencies**: Install all requirements from `requirements.txt` (includes test dependencies)
3. **Async Test Issues**: Use `@pytest.mark.asyncio` for async tests
4. **Mock Issues**: Ensure mocks are properly configured and called

### Debug Mode

Run tests in debug mode:
```bash
pytest --pdb
```

This will drop into the debugger on test failures.

### Verbose Output

For detailed test output:
```bash
pytest -vvv --tb=long
```
