"""
Unit tests for file utilities.
"""

import pytest
import json
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, mock_open

# Add src to path for imports
import sys
sys.path.append(str(Path(__file__).parent.parent / "src"))

from src.utils.file_utils import FileUtils


class TestFileUtils:
    """Test cases for FileUtils class."""
    
    def test_ensure_directory_new_directory(self, temp_dir):
        """Test creating a new directory."""
        new_dir = temp_dir / "new_directory"
        
        result = FileUtils.ensure_directory(new_dir)
        
        assert result == new_dir
        assert new_dir.exists()
        assert new_dir.is_dir()
    
    def test_ensure_directory_existing_directory(self, temp_dir):
        """Test ensuring an existing directory."""
        existing_dir = temp_dir / "existing"
        existing_dir.mkdir()
        
        result = FileUtils.ensure_directory(existing_dir)
        
        assert result == existing_dir
        assert existing_dir.exists()
    
    def test_ensure_directory_nested_path(self, temp_dir):
        """Test creating nested directory structure."""
        nested_dir = temp_dir / "level1" / "level2" / "level3"
        
        result = FileUtils.ensure_directory(nested_dir)
        
        assert result == nested_dir
        assert nested_dir.exists()
        assert (temp_dir / "level1").exists()
        assert (temp_dir / "level1" / "level2").exists()
    
    def test_generate_filename_with_timestamp(self):
        """Test filename generation with timestamp."""
        with patch('src.utils.file_utils.datetime') as mock_datetime:
            mock_datetime.now.return_value.strftime.return_value = "20240101_120000"
            
            filename = FileUtils.generate_filename("test", "txt", include_timestamp=True)
            
            assert filename == "test_20240101_120000.txt"
    
    def test_generate_filename_without_timestamp(self):
        """Test filename generation without timestamp."""
        filename = FileUtils.generate_filename("test", "txt", include_timestamp=False)
        
        assert filename == "test.txt"
    
    def test_save_json_success(self, temp_dir, mock_json_data):
        """Test successful JSON file saving."""
        file_path = temp_dir / "test.json"
        
        with patch('builtins.open', mock_open()) as mock_file:
            result = FileUtils.save_json(mock_json_data, file_path)
        
        assert result is True
        mock_file.assert_called_once_with(file_path, 'w', encoding='utf-8')
        
        # Verify JSON was written correctly
        write_calls = mock_file().write.call_args_list
        if write_calls:
            # The mock might have multiple write calls, so we need to join them
            written_content = ''.join(call[0][0] for call in write_calls)
            parsed_data = json.loads(written_content)
            assert parsed_data == mock_json_data
    
    def test_save_json_custom_indent(self, temp_dir, mock_json_data):
        """Test JSON saving with custom indent."""
        file_path = temp_dir / "test.json"
        
        with patch('builtins.open', mock_open()):
            result = FileUtils.save_json(mock_json_data, file_path, indent=4)
        
        assert result is True
    
    def test_save_json_io_error(self, temp_dir, mock_json_data):
        """Test JSON saving with IO error."""
        file_path = temp_dir / "test.json"
        
        with patch('builtins.open', mock_open()) as mock_file:
            mock_file.side_effect = IOError("Permission denied")
            
            result = FileUtils.save_json(mock_json_data, file_path)
        
        assert result is False
    
    def test_load_json_success(self, temp_dir, mock_json_data):
        """Test successful JSON file loading."""
        file_path = temp_dir / "test.json"
        
        with patch('builtins.open', mock_open(read_data=json.dumps(mock_json_data))):
            result = FileUtils.load_json(file_path)
        
        assert result == mock_json_data
    
    def test_load_json_file_not_found(self, temp_dir):
        """Test JSON loading when file doesn't exist."""
        file_path = temp_dir / "nonexistent.json"
        
        with patch('builtins.open', mock_open()) as mock_file:
            mock_file.side_effect = FileNotFoundError("File not found")
            
            result = FileUtils.load_json(file_path)
        
        assert result is None
    
    def test_load_json_invalid_json(self, temp_dir):
        """Test JSON loading with invalid JSON content."""
        file_path = temp_dir / "invalid.json"
        
        with patch('builtins.open', mock_open(read_data="invalid json content")):
            result = FileUtils.load_json(file_path)
        
        assert result is None
    
    def test_load_json_io_error(self, temp_dir):
        """Test JSON loading with IO error."""
        file_path = temp_dir / "test.json"
        
        with patch('builtins.open', mock_open()) as mock_file:
            mock_file.side_effect = IOError("Permission denied")
            
            result = FileUtils.load_json(file_path)
        
        assert result is None
    
    def test_clean_filename_basic(self):
        """Test basic filename cleaning."""
        dirty_name = "test<file>name.txt"
        clean_name = FileUtils.clean_filename(dirty_name)
        
        assert clean_name == "test_file_name.txt"
    
    def test_clean_filename_all_invalid_chars(self):
        """Test cleaning all invalid characters."""
        dirty_name = '<>:"/\\|?*'
        clean_name = FileUtils.clean_filename(dirty_name)
        
        assert clean_name == "_________"
    
    def test_clean_filename_custom_replacement(self):
        """Test filename cleaning with custom replacement."""
        dirty_name = "test<file>name.txt"
        clean_name = FileUtils.clean_filename(dirty_name, replacement="-")
        
        assert clean_name == "test-file-name.txt"
    
    def test_clean_filename_leading_trailing_spaces(self):
        """Test cleaning leading and trailing spaces and periods."""
        dirty_name = " . test file . "
        clean_name = FileUtils.clean_filename(dirty_name)
        
        assert clean_name == "test file"
    
    def test_clean_filename_empty_result(self):
        """Test cleaning filename that results in empty string."""
        dirty_name = "   .   "
        clean_name = FileUtils.clean_filename(dirty_name)
        
        assert clean_name == "unnamed_file"
    
    def test_get_file_stats_empty_list(self):
        """Test file stats with empty file list."""
        stats = FileUtils.get_file_stats([])
        
        expected = {
            'total_files': 0,
            'file_types': {},
            'total_size_bytes': 0,
            'files_with_content': 0
        }
        assert stats == expected
    
    def test_get_file_stats_with_files(self):
        """Test file stats with file data."""
        files_data = [
            {
                'title': 'document1.pdf',
                'size_bytes': 1024,
                'content': 'This is extracted content'
            },
            {
                'title': 'document2.docx',
                'size_bytes': 2048,
                'content': '[Error - extraction failed]'
            },
            {
                'title': 'document3.xlsx',
                'size_bytes': 512,
                'content': 'More extracted content'
            }
        ]
        
        stats = FileUtils.get_file_stats(files_data)
        
        assert stats['total_files'] == 3
        assert stats['file_types'] == {'pdf': 1, 'docx': 1, 'xlsx': 1}
        assert stats['total_size_bytes'] == 3584
        assert stats['total_size_mb'] == 0.0  # 3584 bytes = 0.0034 MB, rounded to 0.0
        assert stats['files_with_content'] == 2  # Only 2 files have valid content
        assert stats['extraction_rate'] == 66.7  # 2/3 * 100
    
    def test_get_file_stats_no_extension(self):
        """Test file stats with files that have no extension."""
        files_data = [
            {
                'title': 'document_without_extension',
                'size_bytes': 1024,
                'content': 'Content'
            }
        ]
        
        stats = FileUtils.get_file_stats(files_data)
        
        assert stats['file_types'] == {'no_extension': 1}
    
    def test_get_file_stats_missing_size(self):
        """Test file stats with missing size information."""
        files_data = [
            {
                'title': 'document.pdf',
                'content': 'Content'
                # No size_bytes field
            }
        ]
        
        stats = FileUtils.get_file_stats(files_data)
        
        assert stats['total_size_bytes'] == 0
    
    def test_format_file_size_bytes(self):
        """Test file size formatting for bytes."""
        size_str = FileUtils.format_file_size(512)
        assert size_str == "512 B"
    
    def test_format_file_size_kilobytes(self):
        """Test file size formatting for kilobytes."""
        size_str = FileUtils.format_file_size(1536)  # 1.5 KB
        assert size_str == "1.5 KB"
    
    def test_format_file_size_megabytes(self):
        """Test file size formatting for megabytes."""
        size_str = FileUtils.format_file_size(2097152)  # 2 MB
        assert size_str == "2.0 MB"
    
    def test_format_file_size_gigabytes(self):
        """Test file size formatting for gigabytes."""
        size_str = FileUtils.format_file_size(2147483648)  # 2 GB
        assert size_str == "2.0 GB"