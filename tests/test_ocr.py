"""
Unit tests for OCR module.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

# Add src to path for imports
import sys
sys.path.append(str(Path(__file__).parent.parent / "src"))

from src.ocr.base_worker import BaseOCRWorker
from src.ocr.factory import OCRFactory
from src.ocr.workers.mistral_worker import MistralOCRWorker
from src.ocr.workers.azure_worker import AzureOCRWorker
from src.utils.exceptions import OCRConfigurationError, OCRExtractionError


class TestBaseOCRWorker:
    """Test cases for BaseOCRWorker abstract class."""
    
    def test_init_success(self):
        """Test successful BaseOCRWorker initialization."""
        config = {'api_key': 'test_key'}
        
        # Create a concrete implementation for testing
        class TestOCRWorker(BaseOCRWorker):
            def extract_text(self, file_content, file_path=None):
                return "extracted text"
            
            def is_available(self):
                return True
            
            def get_name(self):
                return "Test Worker"
        
        worker = TestOCRWorker(config)
        
        assert worker.config == config
    
    def test_init_no_config(self):
        """Test BaseOCRWorker initialization with no config."""
        class TestOCRWorker(BaseOCRWorker):
            def extract_text(self, file_content, file_path=None):
                return "extracted text"
            
            def is_available(self):
                return True
            
            def get_name(self):
                return "Test Worker"
        
        worker = TestOCRWorker()
        
        assert worker.config == {}
    
    def test_init_exception(self):
        """Test BaseOCRWorker initialization with exception."""
        class TestOCRWorker(BaseOCRWorker):
            def __init__(self, config=None):
                super().__init__(config)
                raise Exception("Init failed")
            
            def extract_text(self, file_content, file_path=None):
                return "extracted text"
            
            def is_available(self):
                return True
            
            def get_name(self):
                return "Test Worker"
        
        with pytest.raises(Exception, match="Init failed"):
            TestOCRWorker()


class TestMistralOCRWorker:
    """Test cases for MistralOCRWorker class."""
    
    def test_init_success(self, mock_config):
        """Test successful MistralOCRWorker initialization."""
        worker = MistralOCRWorker(config=mock_config)
        
        assert worker.config == mock_config
        assert worker.api_key == 'test_mistral_key'
    
    def test_init_missing_api_key(self):
        """Test MistralOCRWorker initialization with missing API key."""
        config = {}
        
        with pytest.raises(OCRConfigurationError, match="Mistral API key not found"):
            MistralOCRWorker(config=config)
    
    def test_get_name(self, mock_config):
        """Test getting worker name."""
        worker = MistralOCRWorker(config=mock_config)
        
        assert worker.get_name() == "Mistral OCR Worker"
    
    def test_is_available_with_key(self, mock_config):
        """Test availability check with API key."""
        worker = MistralOCRWorker(config=mock_config)
        
        assert worker.is_available() is True
    
    def test_is_available_without_key(self):
        """Test availability check without API key."""
        config = {'mistral_api_key': 'test_key'}  # Provide key so worker can be created
        worker = MistralOCRWorker(config=config)
        
        # Mock the client to be None to simulate no API key scenario
        worker.api_key = None
        worker.client = None
        
        assert worker.is_available() is False
    
    def test_extract_text_success(self, mock_config, mock_file_content):
        """Test successful text extraction."""
        worker = MistralOCRWorker(config=mock_config)
        
        # Mock the Mistral OCR API response
        mock_ocr_response = Mock()
        mock_ocr_response.text = "Extracted text content"
        
        with patch.object(worker.client.ocr, 'process', return_value=mock_ocr_response):
            result = worker.extract_text(mock_file_content, Path("test.pdf"))
        
        assert "Extracted text content" in result
    
    def test_extract_text_api_error(self, mock_config, mock_file_content):
        """Test text extraction with API error."""
        worker = MistralOCRWorker(config=mock_config)
        
        # Mock the client to raise an API error
        api_error = Exception("unauthorized")
        with patch.object(worker.client.ocr, 'process', side_effect=api_error):
            result = worker.extract_text(mock_file_content, Path("test.pdf"))
        
        assert result == "[OCR Error: Invalid API key]"
    
    def test_extract_text_network_error(self, mock_config, mock_file_content):
        """Test text extraction with network error."""
        worker = MistralOCRWorker(config=mock_config)
        
        # Mock the client to raise a network error
        network_error = Exception("Network error")
        with patch.object(worker.client.ocr, 'process', side_effect=network_error):
            result = worker.extract_text(mock_file_content, Path("test.pdf"))
        
        assert result == "[OCR Error: Network error]"
    
    def test_extract_text_invalid_json(self, mock_config, mock_file_content):
        """Test text extraction with invalid JSON response."""
        worker = MistralOCRWorker(config=mock_config)
        
        # Mock the client to return an unexpected response structure
        mock_ocr_response = Mock()
        # Remove the problematic attributes to force the code to go through model_dump path
        del mock_ocr_response.text
        del mock_ocr_response.content
        del mock_ocr_response.extracted_text
        mock_ocr_response.model_dump.return_value = {'unexpected': 'format'}
        
        with patch.object(worker.client.ocr, 'process', return_value=mock_ocr_response):
            result = worker.extract_text(mock_file_content, Path("test.pdf"))
        
        assert result == "[No text extracted from PDF]"


class TestAzureOCRWorker:
    """Test cases for AzureOCRWorker class."""
    
    def test_init_success(self, mock_config):
        """Test successful AzureOCRWorker initialization."""
        worker = AzureOCRWorker(config=mock_config)
        
        assert worker.config == mock_config
        assert worker.endpoint == 'https://test-endpoint.com/'
        assert worker.api_key == 'test_azure_key'
    
    def test_init_missing_endpoint(self):
        """Test AzureOCRWorker initialization with missing endpoint."""
        config = {'azure_document_intelligence_key': 'test_key'}
        
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(OCRConfigurationError, match="Azure Document Intelligence endpoint not found"):
                AzureOCRWorker(config=config)
    
    def test_init_missing_api_key(self):
        """Test AzureOCRWorker initialization with missing API key."""
        config = {'azure_document_intelligence_endpoint': 'https://test.com/'}
        
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(OCRConfigurationError, match="Azure Document Intelligence API key not found"):
                AzureOCRWorker(config=config)
    
    def test_get_name(self, mock_config):
        """Test getting worker name."""
        worker = AzureOCRWorker(config=mock_config)
        
        assert worker.get_name() == "Azure Document Intelligence Worker"
    
    def test_is_available_with_credentials(self, mock_config):
        """Test availability check with credentials."""
        worker = AzureOCRWorker(config=mock_config)
        
        assert worker.is_available() is True
    
    def test_is_available_without_credentials(self):
        """Test availability check without credentials."""
        config = {
            'azure_document_intelligence_endpoint': 'https://test.com',
            'azure_document_intelligence_key': 'test_key'
        }  # Provide credentials so worker can be created
        worker = AzureOCRWorker(config=config)
        
        # Mock the credentials to be None to simulate missing credentials scenario
        worker.endpoint = None
        worker.api_key = None
        
        assert worker.is_available() is False
    
    @patch('requests.post')
    def test_extract_text_success(self, mock_post, mock_config, mock_file_content):
        """Test successful text extraction."""
        # Mock the initial POST request for analysis
        mock_response = Mock()
        mock_response.status_code = 202
        mock_response.headers = {'Operation-Location': 'https://test.com/operations/123'}
        mock_post.return_value = mock_response
        
        worker = AzureOCRWorker(config=mock_config)
        
        # Mock the polling method and the text extraction
        mock_result = {
            'analyzeResult': {
                'content': 'Extracted text content'
            }
        }
        with patch.object(worker, '_poll_for_results', return_value=mock_result), \
             patch.object(worker, '_extract_text_from_result', return_value="Extracted text content"):
            result = worker.extract_text(mock_file_content, Path("test.pdf"))
        
        assert result == "Extracted text content"
        mock_post.assert_called_once()
    
    @patch('requests.post')
    def test_extract_text_api_error(self, mock_post, mock_config, mock_file_content):
        """Test text extraction with API error."""
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = "Bad Request"
        mock_post.return_value = mock_response
        
        worker = AzureOCRWorker(config=mock_config)
        
        # When API returns error status, Azure worker returns empty string
        result = worker.extract_text(mock_file_content, Path("test.pdf"))
        assert result == ""
    
    @patch('requests.post')
    def test_extract_text_network_error(self, mock_post, mock_config, mock_file_content):
        """Test text extraction with network error."""
        mock_post.side_effect = Exception("Network error")
        
        worker = AzureOCRWorker(config=mock_config)
        
        # The Azure worker raises OCRExtractionError on failures
        with pytest.raises(OCRExtractionError):
            worker.extract_text(mock_file_content, Path("test.pdf"))
    
    @patch('requests.get')
    def test_poll_for_results_success(self, mock_get, mock_config):
        """Test successful result polling."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'status': 'succeeded',
            'analyzeResult': {
                'content': 'Extracted text content'
            }
        }
        mock_get.return_value = mock_response
        
        worker = AzureOCRWorker(config=mock_config)
        result = worker._poll_for_results('https://test.com/operations/123')
        
        # _poll_for_results returns the full result object, not the extracted text
        assert result['status'] == 'succeeded'
        assert result['analyzeResult']['content'] == 'Extracted text content'
    
    @patch('requests.get')
    def test_poll_for_results_failed(self, mock_get, mock_config):
        """Test result polling with failed status."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'status': 'failed',
            'error': {'message': 'Processing failed'}
        }
        mock_get.return_value = mock_response
        
        worker = AzureOCRWorker(config=mock_config)
        result = worker._poll_for_results('https://test.com/operations/123')
        
        # _poll_for_results returns None when status is failed
        assert result is None
    
    @patch('requests.get')
    def test_poll_for_results_timeout(self, mock_get, mock_config):
        """Test result polling with timeout."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'status': 'running'}
        mock_get.return_value = mock_response
        
        worker = AzureOCRWorker(config=mock_config)
        
        with patch('time.sleep'):  # Speed up the test
            result = worker._poll_for_results('https://test.com/operations/123')
        
        # _poll_for_results returns None when it times out
        assert result is None
    
    def test_extract_text_from_result_with_content(self, mock_config):
        """Test text extraction from result with direct content."""
        worker = AzureOCRWorker(config=mock_config)
        
        result = {
            'analyzeResult': {
                'content': 'Extracted text content'
            }
        }
        
        text = worker._extract_text_from_result(result)
        assert text == 'Extracted text content'
    
    def test_extract_text_from_result_with_paragraphs(self, mock_config):
        """Test text extraction from result with paragraphs."""
        worker = AzureOCRWorker(config=mock_config)
        
        result = {
            'analyzeResult': {
                'paragraphs': [
                    {'content': 'First paragraph'},
                    {'content': 'Second paragraph'}
                ]
            }
        }
        
        text = worker._extract_text_from_result(result)
        assert text == 'First paragraph\n\nSecond paragraph'
    
    def test_extract_text_from_result_with_pages(self, mock_config):
        """Test text extraction from result with page lines."""
        worker = AzureOCRWorker(config=mock_config)
        
        result = {
            'analyzeResult': {
                'pages': [
                    {
                        'lines': [
                            {'content': 'Line 1'},
                            {'content': 'Line 2'}
                        ]
                    },
                    {
                        'lines': [
                            {'content': 'Page 2 Line 1'}
                        ]
                    }
                ]
            }
        }
        
        text = worker._extract_text_from_result(result)
        assert text == 'Line 1\nLine 2\n\nPage 2 Line 1'
    
    def test_extract_text_from_result_empty(self, mock_config):
        """Test text extraction from empty result."""
        worker = AzureOCRWorker(config=mock_config)
        
        result = {'analyzeResult': {}}
        
        text = worker._extract_text_from_result(result)
        assert text == ''


class TestOCRFactory:
    """Test cases for OCRFactory class."""
    
    def test_create_ocr_worker_mistral(self, mock_config):
        """Test creating Mistral OCR worker."""
        # Mock the specialized creation method instead of the class directly
        with patch.object(OCRFactory, '_create_mistral_worker') as mock_create:
            mock_worker = Mock()
            mock_create.return_value = mock_worker
            
            result = OCRFactory.create_ocr_worker('mistral', mock_config)
            
            assert result == mock_worker
            mock_create.assert_called_once_with(mock_config)
    
    def test_create_ocr_worker_azure(self, mock_config):
        """Test creating Azure OCR worker."""
        # Mock the specialized creation method instead of the class directly
        with patch.object(OCRFactory, '_create_azure_worker') as mock_create:
            mock_worker = Mock()
            mock_create.return_value = mock_worker
            
            result = OCRFactory.create_ocr_worker('azure', mock_config)
            
            assert result == mock_worker
            mock_create.assert_called_once_with(mock_config)
    
    def test_create_ocr_worker_unsupported(self, mock_config):
        """Test creating unsupported OCR worker."""
        # The factory returns None for unsupported types rather than raising ValueError
        result = OCRFactory.create_ocr_worker('unsupported', mock_config)
        assert result is None
    
    def test_get_available_workers_mistral_only(self, mock_config):
        """Test getting available workers with only Mistral available."""
        # Mock the create_ocr_worker method to control what workers are created
        with patch.object(OCRFactory, 'create_ocr_worker') as mock_create:
            def create_side_effect(worker_type, *args):
                mock_worker = Mock()
                if worker_type == 'mistral':
                    mock_worker.is_available.return_value = True
                elif worker_type == 'azure':
                    mock_worker.is_available.return_value = False
                return mock_worker
            
            mock_create.side_effect = create_side_effect
            
            workers = OCRFactory.get_available_workers()
            
            assert workers == {'mistral': True, 'azure': False}
    
    def test_get_available_workers_azure_only(self, mock_config):
        """Test getting available workers with only Azure available."""
        # Mock the create_ocr_worker method to control what workers are created
        with patch.object(OCRFactory, 'create_ocr_worker') as mock_create:
            def create_side_effect(worker_type, *args):
                mock_worker = Mock()
                if worker_type == 'mistral':
                    mock_worker.is_available.return_value = False
                elif worker_type == 'azure':
                    mock_worker.is_available.return_value = True
                return mock_worker
            
            mock_create.side_effect = create_side_effect
            
            workers = OCRFactory.get_available_workers()
            
            assert workers == {'mistral': False, 'azure': True}
    
    def test_get_available_workers_both_available(self, mock_config):
        """Test getting available workers with both available."""
        # Mock the create_ocr_worker method to control what workers are created
        with patch.object(OCRFactory, 'create_ocr_worker') as mock_create:
            def create_side_effect(worker_type, *args):
                mock_worker = Mock()
                mock_worker.is_available.return_value = True
                return mock_worker
            
            mock_create.side_effect = create_side_effect
            
            workers = OCRFactory.get_available_workers()
            
            assert workers == {'mistral': True, 'azure': True}
    
    def test_get_available_workers_none_available(self, mock_config):
        """Test getting available workers with none available."""
        # Mock the create_ocr_worker method to control what workers are created
        with patch.object(OCRFactory, 'create_ocr_worker') as mock_create:
            def create_side_effect(worker_type, *args):
                mock_worker = Mock()
                mock_worker.is_available.return_value = False
                return mock_worker
            
            mock_create.side_effect = create_side_effect
            
            workers = OCRFactory.get_available_workers()
            
            assert workers == {'mistral': False, 'azure': False}
    
    def test_get_best_available_worker_azure_preferred(self, mock_config):
        """Test getting best available worker with Azure preferred."""
        # Mock the create_ocr_worker method to control worker creation
        with patch.object(OCRFactory, 'create_ocr_worker') as mock_create:
            mock_azure_worker = Mock()
            mock_azure_worker.is_available.return_value = True
            mock_mistral_worker = Mock()
            mock_mistral_worker.is_available.return_value = True
            
            def create_side_effect(worker_type, config=None):
                if worker_type == 'azure':
                    return mock_azure_worker
                elif worker_type == 'mistral':
                    return mock_mistral_worker
                return None
            
            mock_create.side_effect = create_side_effect
            
            worker = OCRFactory.get_best_available_worker(mock_config)
            
            # Azure should be preferred (factory preference order is ['azure', 'mistral'])
            assert worker == mock_azure_worker
    
    def test_get_best_available_worker_mistral_fallback(self, mock_config):
        """Test getting best available worker with Mistral as fallback."""
        # Mock the create_ocr_worker method to control worker creation
        with patch.object(OCRFactory, 'create_ocr_worker') as mock_create:
            mock_azure_worker = Mock()
            mock_azure_worker.is_available.return_value = False  # Azure unavailable
            mock_mistral_worker = Mock()
            mock_mistral_worker.is_available.return_value = True  # Mistral available
            
            def create_side_effect(worker_type, config=None):
                if worker_type == 'azure':
                    return mock_azure_worker
                elif worker_type == 'mistral':
                    return mock_mistral_worker
                return None
            
            mock_create.side_effect = create_side_effect
            
            worker = OCRFactory.get_best_available_worker(mock_config)
            
            # Mistral should be used as fallback when Azure is unavailable
            assert worker == mock_mistral_worker
    
    def test_get_best_available_worker_none_available(self, mock_config):
        """Test getting best available worker with none available."""
        # Mock the create_ocr_worker method to control worker creation
        with patch.object(OCRFactory, 'create_ocr_worker') as mock_create:
            mock_azure_worker = Mock()
            mock_azure_worker.is_available.return_value = False
            mock_mistral_worker = Mock()
            mock_mistral_worker.is_available.return_value = False
            
            def create_side_effect(worker_type, config=None):
                if worker_type == 'azure':
                    return mock_azure_worker
                elif worker_type == 'mistral':
                    return mock_mistral_worker
                return None
            
            mock_create.side_effect = create_side_effect
            
            worker = OCRFactory.get_best_available_worker(mock_config)
            
            assert worker is None
