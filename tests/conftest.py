"""
Pytest configuration and shared fixtures for unit tests.
"""

import pytest
import tempfile
import os
from pathlib import Path
from unittest.mock import Mock, patch
from typing import Dict, Any


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        yield Path(tmp_dir)


@pytest.fixture
def mock_config():
    """Mock configuration for testing."""
    return {
        'mistral_api_key': 'test_mistral_key',
        'azure_document_intelligence_endpoint': 'https://test-endpoint.com/',
        'azure_document_intelligence_key': 'test_azure_key',
        'azure_client_id': 'test_client_id',
        'azure_client_secret': 'test_client_secret',
        'azure_tenant_id': 'test_tenant_id'
    }


@pytest.fixture
def mock_azure_credentials():
    """Mock Azure credentials for testing."""
    return {
        'AZURE_CLIENT_ID': 'test_client_id',
        'AZURE_CLIENT_SECRET': 'test_client_secret',
        'AZURE_TENANT_ID': 'test_tenant_id'
    }


@pytest.fixture
def mock_file_content():
    """Mock file content for testing."""
    return b"This is test file content for unit testing."


@pytest.fixture
def mock_json_data():
    """Mock JSON data for testing."""
    return {
        'test_key': 'test_value',
        'nested': {
            'key': 'value'
        },
        'list': [1, 2, 3]
    }


@pytest.fixture
def mock_extraction_result():
    """Mock extraction result for testing."""
    return {
        'document_id': 'test_doc_123',
        'title': 'Test Document.pdf',
        'content': 'This is extracted content from the document.',
        'created_at': '2024-01-01T10:00:00Z',
        'modified_at': '2024-01-01T11:00:00Z',
        'size_bytes': 1024,
        'source': 'sharepoint',
        'url': 'https://test.sharepoint.com/sites/test/Documents/Test Document.pdf'
    }


@pytest.fixture
def mock_site_info():
    """Mock SharePoint site information."""
    return {
        'id': 'test_site_id',
        'name': 'Test Site',
        'url': 'https://test.sharepoint.com/sites/test',
        'displayName': 'Test Site Display Name'
    }


@pytest.fixture
def mock_drive_info():
    """Mock SharePoint drive information."""
    return {
        'id': 'test_drive_id',
        'name': 'Documents',
        'driveType': 'documentLibrary'
    }


@pytest.fixture
def mock_graph_response():
    """Mock Graph API response."""
    return {
        'value': [
            {
                'id': 'test_item_1',
                'name': 'Test Document 1.pdf',
                'size': 1024,
                'lastModifiedDateTime': '2024-01-01T10:00:00Z'
            },
            {
                'id': 'test_item_2', 
                'name': 'Test Document 2.docx',
                'size': 2048,
                'lastModifiedDateTime': '2024-01-01T11:00:00Z'
            }
        ]
    }


@pytest.fixture
def mock_requests_response():
    """Mock requests response for testing."""
    response = Mock()
    response.status_code = 200
    response.json.return_value = {'access_token': 'test_token'}
    response.text = '{"access_token": "test_token"}'
    response.raise_for_status.return_value = None
    return response


@pytest.fixture
def mock_ocr_response():
    """Mock OCR response for testing."""
    return {
        'text': 'This is extracted text from OCR processing.',
        'confidence': 0.95,
        'metadata': {
            'worker': 'test_worker',
            'processing_time': 1.5
        }
    }


@pytest.fixture
def mock_rate_limit_config():
    """Mock rate limit configuration."""
    return {
        'requests_per_second': 10.0,
        'requests_per_minute': 600.0,
        'max_retries': 3,
        'base_delay': 1.0
    }


@pytest.fixture(autouse=True)
def setup_test_env():
    """Set up test environment variables."""
    with patch.dict(os.environ, {
        'AZURE_CLIENT_ID': 'test_client_id',
        'AZURE_CLIENT_SECRET': 'test_client_secret', 
        'AZURE_TENANT_ID': 'test_tenant_id',
        'MISTRAL_API_KEY': 'test_mistral_key',
        'AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT': 'https://test-endpoint.com/',
        'AZURE_DOCUMENT_INTELLIGENCE_KEY': 'test_azure_key'
    }):
        yield
