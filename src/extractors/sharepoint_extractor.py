"""
SharePoint document extractor using Microsoft Graph API.
"""

import logging
import requests
import sys
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from urllib.parse import quote
from pathlib import Path

from .base_extractor import BaseExtractor
from .content_extractor import ContentExtractor
try:
    from ..utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )
except ImportError:
    # Fallback for when running tests or direct execution
    from utils.exceptions import (
        SharePointExtractionError, AuthenticationError, SiteAccessError, 
        ContentExtractionError, ConfigurationError, RateLimitError
    )

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent))
from utils.rate_limiter import RateLimitedClient, RateLimitConfig

# Import timezone utilities
from ..utils.timezone_utils import convert_sharepoint_to_database_format, get_aest_now_for_database

logger = logging.getLogger(__name__)

class SharePointExtractor(BaseExtractor):
    """Extracts documents and content from SharePoint sites."""
    
    # Define file types that should be skipped
    SKIP_EXTENSIONS = [
        # Image files
        '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.tiff', '.ico', '.svg', '.webp',
        # Video files
        '.mp4', '.avi', '.mov', '.wmv', '.flv', '.mkv', '.webm', '.m4v', '.mpg', '.mpeg',
        # Audio files
        '.mp3', '.wav', '.flac', '.aac', '.ogg', '.wma', '.m4a',
        # Archive files (excluding .zip which we'll process)
        '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz',
        # Executable and compiled files
        '.exe', '.dll', '.so', '.dylib', '.app', '.deb', '.rpm', '.msi', '.dmg',
        # Development files
        '.class', '.jar', '.war', '.ear', '.pyc', '.pyo', '.o', '.a',
        # Database files
        '.bin', '.dat', '.db', '.sqlite', '.mdb', '.accdb',
        # Design/CAD files
        '.psd', '.ai', '.sketch', '.fig', '.dwg', '.dxf', '.stl',
        # Notebook files (as you mentioned)
        '.ipynb',
        # URL shortcut files
        '.url', '.webloc', '.lnk',
        # Other unsupported formats
        '.pub', '.indd', '.qxp', '.ods', '.odp', '.odt'
    ]
    
    @classmethod
    def should_skip_file(cls, file_name: str) -> bool:
        """
        Check if a file should be skipped based on its name/extension.
        
        Args:
            file_name: Name of the file
            
        Returns:
            True if file should be skipped, False otherwise
        """
        file_name_lower = file_name.lower()
        
        # Skip macOS resource fork files
        if file_name.startswith('._'):
            return True
            
        # Skip temporary files (Microsoft Office temp files)
        if file_name.startswith('~$') or file_name.startswith('.~') or file_name.startswith('~'):
            return True
        
        # Skip system files
        system_files = ['.DS_Store', 'Thumbs.db', 'desktop.ini', '.gitignore', '.dockerignore']
        if file_name in system_files:
            return True
        
        # Skip files with unsupported extensions
        if any(file_name_lower.endswith(ext) for ext in cls.SKIP_EXTENSIONS):
            return True
            
        return False
    
    def __init__(self, access_token: str = None, authenticator=None, rate_limit_delay: float = 0.1, 
                 enable_content_extraction: bool = True, max_file_size_bytes: int = 100 * 1024 * 1024,
                 config=None):
        """
        Initialize the SharePoint extractor.
        
        Args:
            access_token: Microsoft Graph API access token (deprecated, use authenticator)
            authenticator: GraphAuthenticator instance for automatic token refresh
            rate_limit_delay: Delay between API calls
            enable_content_extraction: Whether to extract file contents
            max_file_size_bytes: Maximum file size to process for content extraction
            config: Configuration object for OCR settings
        """
        super().__init__(access_token, authenticator, rate_limit_delay)
        self.enable_content_extraction = enable_content_extraction
        self.max_file_size_bytes = max_file_size_bytes
        self.config = config
        
        # Get current access token from authenticator if available
        current_token = access_token
        if authenticator:
            current_token = authenticator.get_access_token()
        
        self.content_extractor = (ContentExtractor(config=config, access_token=current_token) 
                                if enable_content_extraction else None)
        
        # Initialize rate-limited HTTP client
        sharepoint_config = RateLimitConfig(
            requests_per_second=8.0,  # Conservative for SharePoint
            requests_per_minute=400.0,
            max_retries=5,
            base_delay=1.0
        )
        self.http_client = RateLimitedClient("sharepoint_extractor", sharepoint_config)
        
        # Set authorization header for the HTTP client
        self.http_client.session.headers.update({
            'Authorization': f'Bearer {current_token}',
            'Accept': 'application/json'
        })
    
    def _refresh_content_extractor_token(self):
        """Refresh the access token in the content extractor and its enhancement pipeline."""
        if self.content_extractor and self.authenticator:
            try:
                new_token = self.authenticator.get_access_token(force_refresh=True)
                if new_token:
                    # Update the content extractor's access token
                    self.content_extractor.access_token = new_token
                    # Update the enhancement pipeline's access token using the new method
                    self.content_extractor.enhancement_pipeline.update_access_token(new_token)
                    logger.info("Content extractor token refreshed successfully")
                    return True
                else:
                    logger.error("Failed to get new access token for content extractor")
                    return False
            except Exception as e:
                logger.error(f"Error refreshing content extractor token: {e}")
                return False
        return False
    
    def _refresh_authorization_header(self) -> bool:
        """
        Refresh the authorization header with a new token.
        Override to also refresh content extractor token.
        
        Returns:
            True if token was refreshed successfully, False otherwise
        """
        # Call parent method first
        success = super()._refresh_authorization_header()
        
        # Also refresh content extractor token
        if success:
            self._refresh_content_extractor_token()
        
        return success
    
    def _make_api_call_with_retry(self, method: str, url: str, operation: str, **kwargs):
        """
        Make API call with automatic retry on authentication failure.
        
        Args:
            method: HTTP method ('GET', 'POST', etc.)
            url: API endpoint URL
            operation: Description of the operation for logging
            **kwargs: Additional arguments for requests
            
        Returns:
            Response JSON data or None on error
        """
        import requests
        
        # First attempt
        response = requests.request(method, url, headers=self.headers, timeout=30, **kwargs)
        result = self.handle_api_error(response, operation, retry_on_auth_failure=True)
        
        # If we got the retry indicator, make one retry attempt
        if result == 'RETRY_WITH_NEW_TOKEN':
            logger.info(f"Retrying {operation} with refreshed token")
            response = requests.request(method, url, headers=self.headers, timeout=30, **kwargs)
            result = self.handle_api_error(response, operation, retry_on_auth_failure=False)
        
        return result

    def make_rate_limited_request(self, method: str, url: str, **kwargs) -> Optional[requests.Response]:
        """
        Make rate-limited HTTP request.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            url: Request URL
            **kwargs: Additional request parameters
            
        Returns:
            Response object or None if failed
        """
        return self.http_client.request(method, url, **kwargs)
    
    def get_rate_limit_stats(self) -> Dict[str, Any]:
        """Get rate limiting statistics."""
        return self.http_client.get_stats()
        
    def get_site_info(self, site_url: str) -> Optional[Dict[str, Any]]:
        """
        Get site information from SharePoint URL.
        
        Args:
            site_url: Full SharePoint site URL
            
        Returns:
            Site information dictionary or None if failed
        """
        try:
            url_parts = self.parse_sharepoint_url(site_url)
            hostname = url_parts['hostname']
            site_path = url_parts['site_path']
            
            # Construct API URL based on site path
            if site_path:
                api_url = f"{self.base_url}/sites/{hostname}:{site_path}"
            else:
                # Root site
                api_url = f"{self.base_url}/sites/{hostname}"
            
            logger.debug(f"Getting site info for: {site_url} -> API: {api_url}")
            response = requests.get(api_url, headers=self.headers, timeout=30)
            
            return self.handle_api_error(response, f"get site info for {site_url}")
            
        except Exception as e:
            error_msg = f"Failed to get site info for {site_url}: {e}"
            logger.error(error_msg)
            raise SharePointExtractionError(error_msg) from e
    
    def get_drive_info(self, site_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the default drive for the site.
        
        Args:
            site_id: SharePoint site ID
            
        Returns:
            Drive information dictionary or None if failed
        """
        api_url = f"{self.base_url}/sites/{site_id}/drive"
        
        logger.debug(f"Getting drive info for site: {site_id}")
        response = requests.get(api_url, headers=self.headers, timeout=30)
        
        return self.handle_api_error(response, f"get drive info for site {site_id}")
    
    def get_drives(self, site_id: str) -> List[Dict[str, Any]]:
        """
        Get all drives for a site.
        
        Args:
            site_id: SharePoint site ID
            
        Returns:
            List of drive information dictionaries
        """
        api_url = f"{self.base_url}/sites/{site_id}/drives"
        
        logger.debug(f"Getting drives for site: {site_id}")
        result = self._make_api_call_with_retry('GET', api_url, f"get drives for site {site_id}")
        if result and result.get('value'):
            return result['value']
        return []
    
    def _resolve_drive_and_path(self, site_id: str, folder_path: str) -> Dict[str, Any]:
        """
        Resolve whether the path is in the default drive or in a named drive (document library).
        If the first segment of the path matches a drive name, return that drive and the subpath.
        """
        normalized = folder_path.strip()
        if not normalized:
            normalized = "/"
        if normalized == "/":
            return {"scope": "site", "drive_id": None, "path": "/"}
        
        # First segment of the path
        first_segment = normalized.lstrip('/').split('/')[0]
        drives = self.get_drives(site_id)
        for drive in drives:
            drive_name = (drive.get('name') or '').strip()
            if drive_name and drive_name.lower() == first_segment.lower():
                # Matched a document library; adjust subpath
                sub_segments = normalized.lstrip('/').split('/')[1:]
                adjusted_path = "/" + "/".join(sub_segments) if sub_segments else "/"
                logger.debug(f"Resolved '{first_segment}' as drive '{drive_name}' ({drive.get('id')}). Using subpath '{adjusted_path or '/'}'")
                return {"scope": "drive", "drive_id": drive.get('id'), "path": adjusted_path or "/"}
        
        # No drive match; use default site drive
        return {"scope": "site", "drive_id": None, "path": normalized}
    
    def get_folder_items(self, site_id: str, folder_path: str = "/") -> List[Dict[str, Any]]:
        """
        Get items in a specific folder. Supports default drive and named drives.
        
        Args:
            site_id: SharePoint site ID
            folder_path: Path to the folder
            
        Returns:
            List of items in the folder
        """
        resolution = self._resolve_drive_and_path(site_id, folder_path)
        encoded_path = quote(resolution['path'], safe='/')
        
        if resolution['scope'] == 'drive':
            # Use specific drive
            if resolution['path'] == "/":
                api_url = f"{self.base_url}/drives/{resolution['drive_id']}/root/children"
            else:
                api_url = f"{self.base_url}/drives/{resolution['drive_id']}/root:{encoded_path}:/children"
        else:
            # Default site drive
            if resolution['path'] == "/":
                api_url = f"{self.base_url}/sites/{site_id}/drive/root/children"
            else:
                api_url = f"{self.base_url}/sites/{site_id}/drive/root:{encoded_path}:/children"
        
        # Add select query parameter to explicitly request webUrl field and creator information
        api_url += "?$select=id,name,size,createdDateTime,lastModifiedDateTime,webUrl,file,folder,createdBy"
        
        logger.debug(f"Getting folder items for: {folder_path} -> {api_url}")
        response = requests.get(api_url, headers=self.headers, timeout=30)
        
        result = self.handle_api_error(response, f"get folder items for {folder_path}")
        return result.get('value', []) if result else []
    
    def get_file_content(self, site_id: str, file_path: str, file_size: int = 0, item_id: str = None) -> str:
        """
        Get file content with advanced extraction. Supports default drive and named drives.
        
        Args:
            site_id: SharePoint site ID
            file_path: Path to the file
            file_size: Size of the file in bytes
            item_id: SharePoint item ID (for Graph API conversion)
            
        Returns:
            Extracted file content or description
        """
        if not self.enable_content_extraction:
            return f"[Content extraction disabled - {file_size} bytes]"
        
        if file_size > self.max_file_size_bytes:
            return f"[File too large for extraction - {file_size} bytes - Max: {self.max_file_size_bytes} bytes]"
        
        resolution = self._resolve_drive_and_path(site_id, file_path)
        encoded_path = quote(resolution['path'], safe='/')
        
        if resolution['scope'] == 'drive':
            api_url = f"{self.base_url}/drives/{resolution['drive_id']}/root:{encoded_path}:/content"
        else:
            api_url = f"{self.base_url}/sites/{site_id}/drive/root:{encoded_path}:/content"
        
        try:
            logger.debug(f"Getting file content for: {file_path} -> {api_url}")
            response = requests.get(api_url, headers=self.headers, stream=True, timeout=60)
            
            if response.status_code == 200:
                content_type = response.headers.get('content-type', '').lower()
                file_extension = file_path.split('.')[-1].lower() if '.' in file_path else ''
                
                # Read the file content into memory
                file_content = b''
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        file_content += chunk
                
                # Extract content using content extractor
                return self.content_extractor.get_content_by_type(
                    file_content, content_type, file_extension, file_path, site_id, item_id
                )
            
            else:
                return f"[Content not accessible - HTTP {response.status_code}]"
                
        except Exception as e:
            error_msg = f"Error getting file content for {file_path}: {e}"
            logger.warning(error_msg)
            # Return empty content instead of raising exception to allow file to be processed with metadata
            return ""
    
    def extract_all_files(self, site_id: str, folder_path: str = "/", 
                         current_path: str = "", recursive: bool = True) -> List[Dict[str, Any]]:
        """
        Recursively extract all files from folder structure.
        
        Args:
            site_id: SharePoint site ID
            folder_path: Starting folder path
            current_path: Current path for display purposes
            recursive: Whether to recursively process subfolders
            
        Returns:
            List of extracted file data
        """
        files_data = []
        
        logger.info(f"Extracting files from: {folder_path}")
        items = self.get_folder_items(site_id, folder_path)
        
        for item in items:
            item_name = item.get('name', '')
            item_type = 'folder' if 'folder' in item else 'file'
            
            # Construct display path
            if current_path:
                full_path = f"{current_path}/{item_name}"
            else:
                full_path = item_name
            
            # Construct SharePoint path
            if folder_path == "/":
                sharepoint_path = f"/{item_name}"
            else:
                sharepoint_path = f"{folder_path}/{item_name}"
            
            if item_type == 'folder' and recursive:
                # Skip system and unsupported folders
                skip_folders = [
                    '__MACOSX',      # macOS resource fork folders
                    '.git',          # Git repositories
                    '.svn',          # SVN repositories
                    'node_modules',  # Node.js dependencies
                    '.idea',         # JetBrains IDE files
                    '.vscode',       # VS Code settings
                    '__pycache__',   # Python cache
                    '.DS_Store',     # macOS system files
                    'Thumbs.db',     # Windows thumbnails
                    '$RECYCLE.BIN',  # Windows recycle bin
                    'System Volume Information',  # Windows system folder
                    '.Trash',        # macOS trash
                    '.Spotlight-V100',  # macOS Spotlight index
                    '.TemporaryItems',  # macOS temporary items
                ]
                
                # Check if folder should be skipped
                if any(skip_folder in item_name for skip_folder in skip_folders):
                    logger.debug(f"Skipping system/unsupported folder: {full_path}")
                    continue
                
                # Skip hidden folders (starting with .)
                if item_name.startswith('.'):
                    logger.debug(f"Skipping hidden folder: {full_path}")
                    continue
                
                logger.debug(f"Processing folder: {full_path}")
                try:
                    subfolder_files = self.extract_all_files(
                        site_id, sharepoint_path, full_path, recursive
                    )
                    files_data.extend(subfolder_files)
                except Exception as e:
                    logger.warning(f"Error processing folder {full_path}: {e}")
                    # Continue with other folders instead of failing
                    continue
                
            elif item_type == 'file':
                # Use the centralized skip logic
                if self.should_skip_file(item_name):
                    logger.debug(f"Skipping unsupported file: {full_path}")
                    continue
                    
                logger.debug(f"Processing file: {full_path}")
                
                # Get file metadata
                created_at = item.get('createdDateTime', '')
                modified_at = item.get('lastModifiedDateTime', '')
                
                # Get creator information
                created_by_info = item.get('createdBy', {})
                created_by = 'Unknown'
                if created_by_info:
                    # The createdBy field contains a nested user object
                    user_info = created_by_info.get('user', {})
                    if user_info:
                        created_by = (user_info.get('displayName') or 
                                    user_info.get('userPrincipalName') or 
                                    user_info.get('email') or 
                                    user_info.get('id') or 
                                    'Unknown')
                    else:
                        # Fallback: try to get info directly from createdBy (in case structure is different)
                        created_by = (created_by_info.get('displayName') or 
                                    created_by_info.get('userPrincipalName') or 
                                    created_by_info.get('email') or 
                                    'Unknown')
                
                # Convert SharePoint timestamps (UTC) to database format (AEST)
                if created_at:
                    try:
                        created_at = convert_sharepoint_to_database_format(created_at)
                    except ValueError:
                        pass
                        
                if modified_at:
                    try:
                        modified_at = convert_sharepoint_to_database_format(modified_at)
                    except ValueError:
                        pass
                
                # Get file content with error handling
                file_size = item.get('size', 0)
                item_id = item.get('id', '')
                
                try:
                    content = self.get_file_content(site_id, sharepoint_path, file_size, item_id)
                except Exception as e:
                    logger.warning(f"Error extracting content from {full_path}: {e}")
                    # Continue processing the file with empty content rather than failing
                    content = ""
                    logger.info(f"Processing {full_path} with metadata only (content extraction failed)")
                
                # Note: We've already filtered unsupported files above, so content should be extractable
                # If content extraction still fails for a supported type, we keep the file with empty content
                
                # Get the web URL for the file from Graph API
                web_url = item.get('webUrl', '')
                if not web_url:
                    # If webUrl is not in the item, we can construct it or fetch it
                    logger.warning(f"No webUrl found for item {item_id}, using SharePoint path")
                    web_url = sharepoint_path  # Fallback to relative path
                
                file_data = {
                    'document_id': item.get('id', ''),
                    'title': item_name,
                    'source': sharepoint_path,
                    'url': web_url,
                    'created_at': created_at,
                    'modified_at': modified_at,
                    'created_by': created_by,
                    'content': content
                }
                
                files_data.append(file_data)
                
                # Respect rate limits
                self.respect_rate_limits()
        
        return files_data
    
    def extract(self, site_url: str, folder_paths: List[str] = None, 
                recursive: bool = True) -> Dict[str, Any]:
        """
        Main extraction method.
        
        Args:
            site_url: SharePoint site URL
            folder_paths: List of folder paths to extract (None for root)
            recursive: Whether to recursively process subfolders
            
        Returns:
            Dictionary with site info and extracted files
        """
        logger.info(f"Starting extraction from: {site_url}")
        
        # Get site information
        site_info = self.get_site_info(site_url)
        if not site_info:
            error_msg = f"Failed to get site information for: {site_url}"
            logger.error(error_msg)
            raise SiteAccessError(error_msg)
        
        site_id = site_info['id']
        site_name = site_info.get('displayName', 'Unknown')
        
        logger.info(f"Site ID: {site_id}, Name: {site_name}")
        
        # Default to root if no paths specified
        if folder_paths is None:
            folder_paths = ["/"]
        
        all_files = []
        
        # Extract from each specified path
        for folder_path in folder_paths:
            logger.info(f"Extracting from path: {folder_path}")
            try:
                files = self.extract_all_files(site_id, folder_path, recursive=recursive)
                all_files.extend(files)
            except Exception as e:
                logger.error(f"Failed to extract from path {folder_path}: {e}")
                # Continue with next paths to allow partial success
                continue
        
        result = {
            'site_info': {
                'id': site_id,
                'name': site_name,
                'url': site_url
            },
            'extraction_stats': {
                'total_files': len(all_files),
                'paths_processed': folder_paths,
                'timestamp': get_aest_now_for_database()
            },
            'all_files': all_files,
            'extracted_files': all_files  # For now, all discovered files are considered extracted
        }
        
        logger.info(f"Extraction complete. Found {len(all_files)} files.")
        return result 

    def get_delta_changes(
        self, site_id: str, folder_path: str = "/", cursor_url: Optional[str] = None
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Optional[str]]:
        """
        Get delta changes for a folder using Microsoft Graph delta queries.
        Returns a tuple: (changes, nextLink, deltaLink)
        """
        resolution = self._resolve_drive_and_path(site_id, folder_path)
        encoded_path = quote(resolution['path'], safe='/')

        # Build delta URL based on scope
        if resolution['scope'] == 'drive':
            if resolution['path'] == "/":
                base_url = f"{self.base_url}/drives/{resolution['drive_id']}/root/delta"
            else:
                base_url = f"{self.base_url}/drives/{resolution['drive_id']}/root:{encoded_path}:/delta"
        else:
            if resolution['path'] == "/":
                base_url = f"{self.base_url}/sites/{site_id}/drive/root/delta"
            else:
                base_url = f"{self.base_url}/sites/{site_id}/drive/root:{encoded_path}:/delta"

        url = cursor_url or base_url
        logger.debug(f"Delta query for {folder_path}: {url}")

        response = requests.get(url, headers=self.headers, timeout=60)
        result = self.handle_api_error(response, f"delta query for {folder_path}")
        if not result:
            return [], None, None

        changes = result.get('value', [])
        next_link = result.get('@odata.nextLink')
        delta_link = result.get('@odata.deltaLink')
        return changes, next_link, delta_link 
    
    def _extract_file_info(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract file information from a SharePoint item.
        
        Args:
            item: SharePoint item dictionary from Graph API
            
        Returns:
            Extracted file data dictionary or None if error
        """
        try:
            item_name = item.get('name', '')
            
            # Get created/modified dates and user info
            created_at = item.get('createdDateTime', '')
            modified_at = item.get('lastModifiedDateTime', '')
            created_by = 'Unknown'
            
            if 'createdBy' in item and 'user' in item['createdBy']:
                created_by_info = item['createdBy']['user']
                created_by = (created_by_info.get('displayName') or 
                            created_by_info.get('userPrincipalName') or 
                            created_by_info.get('email') or 
                            'Unknown')
            
            # Convert SharePoint timestamps (UTC) to database format (AEST)
            if created_at:
                try:
                    created_at = convert_sharepoint_to_database_format(created_at)
                except ValueError:
                    pass
                    
            if modified_at:
                try:
                    modified_at = convert_sharepoint_to_database_format(modified_at)
                except ValueError:
                    pass
            
            # Get web URL
            web_url = item.get('webUrl', '')
            item_id = item.get('id', '')
            
            # Build file path from parent reference
            sharepoint_path = item_name
            if 'parentReference' in item and 'path' in item['parentReference']:
                parent_path = item['parentReference']['path']
                # Extract path after '/drive/root:'
                if '/drive/root:' in parent_path:
                    folder_path = parent_path.split('/drive/root:')[1]
                    if folder_path and folder_path != '/':
                        sharepoint_path = f"{folder_path.lstrip('/')}/{item_name}"
            
            file_data = {
                'document_id': item_id,
                'title': item_name,
                'source': sharepoint_path,
                'url': web_url,
                'created_at': created_at,
                'modified_at': modified_at,
                'created_by': created_by,
                'content': ''  # Will be filled by content extraction
            }
            
            return file_data
            
        except Exception as e:
            logger.error(f"Error extracting file info: {e}")
            return None
    
    def extract_single_document_by_id(self, site_id: str, item_id: str) -> Optional[Dict[str, Any]]:
        """
        Extract a single document by its SharePoint item ID.
        
        Args:
            site_id: SharePoint site ID
            item_id: SharePoint item/document ID
            
        Returns:
            Document data dictionary or None if not found/error
        """
        logger.info(f"Extracting single document: site_id={site_id}, item_id={item_id}")
        
        try:
            # Get document metadata from Graph API
            url = f"{self.base_url}/sites/{site_id}/drive/items/{item_id}"
            
            response = requests.get(url, headers=self.headers, timeout=30)
            result = self.handle_api_error(response, f"get document {item_id}")
            
            if not result:
                logger.error(f"Failed to get document metadata for item: {item_id}")
                return None
            
            # Debug logging to understand the response structure
            logger.debug(f"SharePoint response for {item_id}: keys={list(result.keys())}, name={result.get('name', 'N/A')}")
            
            # Check if this is a file (not a folder)
            # Note: Some SharePoint items might not have the 'file' key even if they are files
            # We'll check for the presence of 'folder' key instead, and also check file extension
            if 'folder' in result:
                logger.warning(f"Item {item_id} is a folder, skipping")
                return None
            
            # Additional check: if it has a name with a file extension, treat it as a file
            file_name = result.get('name', '')
            if not file_name or '.' not in file_name:
                logger.warning(f"Item {item_id} has no file extension, skipping")
                return None
            
            # Check if file should be skipped based on its extension
            if self.should_skip_file(file_name):
                logger.info(f"Skipping unsupported file type: {file_name}")
                return None
            
            # Extract file information using existing logic
            extracted_file = self._extract_file_info(result)
            
            if not extracted_file:
                logger.error(f"Failed to extract file info for item: {item_id}")
                return None
            
            # Extract content if enabled
            if self.enable_content_extraction:
                try:
                    # Extract content using the item ID directly
                    file_size = result.get('size', 0)
                    
                    # For single document extraction, download content directly using item ID
                    # This is more reliable than trying to resolve paths
                    api_url = f"{self.base_url}/sites/{site_id}/drive/items/{item_id}/content"
                    logger.debug(f"Getting file content directly via item ID: {api_url}")
                    
                    response = requests.get(api_url, headers=self.headers, stream=True, timeout=60)
                    
                    if response.status_code == 200:
                        content_type = response.headers.get('content-type', '').lower()
                        file_name = result.get('name', '')
                        file_extension = file_name.split('.')[-1].lower() if '.' in file_name else ''
                        
                        # Read the file content into memory
                        file_content = b''
                        for chunk in response.iter_content(chunk_size=8192):
                            if chunk:
                                file_content += chunk
                        
                        # Extract content using content extractor
                        content = self.content_extractor.get_content_by_type(
                            file_content, content_type, file_extension, file_name, site_id, item_id
                        )
                    else:
                        logger.warning(f"Failed to download content for {item_id}: HTTP {response.status_code}")
                        content = f"[Content not accessible - HTTP {response.status_code}]"
                    if content:
                        extracted_file['content'] = content
                    else:
                        extracted_file['content'] = ""
                        logger.warning(f"No content extracted for: {extracted_file.get('title', item_id)}")
                except Exception as e:
                    logger.error(f"Content extraction failed for {item_id}: {e}")
                    extracted_file['content'] = ""
            else:
                extracted_file['content'] = ""
            
            logger.info(f"Successfully extracted document: {extracted_file.get('title', item_id)}")
            return extracted_file
            
        except Exception as e:
            logger.error(f"Error extracting single document {item_id}: {e}")
            return None