#!/usr/bin/env python3
"""
Notification handler for processing Microsoft Graph webhook notifications.
Processes each notification individually for simplicity and maintainability.
"""

import json
import logging
import os
import sys
import requests
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from src.auth.graph_auth import GraphAuthenticator
from webhook.document_processor import DocumentProcessor
from src.utils.timezone_utils import get_aest_now, parse_sharepoint_timestamp, AEST

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)



class NotificationHandler:
    """Handles incoming Microsoft Graph webhook notifications."""
    
    def __init__(self, config_path: str = 'config/sites_config.json'):
        """
        Initialize notification handler.
        
        Args:
            config_path: Path to sites configuration file
        """
        self.config_path = Path(config_path)
        self.config = self._load_config()
        
        # Load environment variables
        env_path = Path(__file__).parent.parent / '.env'
        load_dotenv(env_path)
        
        # Initialize authenticator
        self.authenticator = self._init_authenticator()
        
        # Initialize document processor
        self.document_processor = DocumentProcessor(
            authenticator=self.authenticator,
            config=self.config
        )
        
        logger.info("Notification handler initialized")
    
    def _load_config(self) -> Dict[str, Any]:
        """Load sites configuration file."""
        try:
            with open(self.config_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config from {self.config_path}: {e}")
            return {}
    
    def _init_authenticator(self) -> GraphAuthenticator:
        """Initialize Graph API authenticator."""
        tenant_id = os.getenv('AZURE_TENANT_ID')
        client_id = os.getenv('AZURE_CLIENT_ID')
        client_secret = os.getenv('AZURE_CLIENT_SECRET')
        
        if not all([tenant_id, client_id, client_secret]):
            raise ValueError("Missing Azure credentials in environment variables")
        
        return GraphAuthenticator(
            tenant_id=tenant_id,
            client_id=client_id,
            client_secret=client_secret
        )
    
    def _get_delta_tokens_file(self) -> Path:
        """Get path to delta tokens storage file."""
        return Path(__file__).parent / "delta_tokens.json"
    
    def _load_delta_token(self, site_id: str) -> Optional[str]:
        """
        Load stored delta token for a site.
        
        Args:
            site_id: SharePoint site ID
            
        Returns:
            Delta token URL or None if not found
        """
        try:
            tokens_file = self._get_delta_tokens_file()
            if not tokens_file.exists():
                logger.debug(f"No delta tokens file found at {tokens_file}")
                return None
            
            with open(tokens_file, 'r') as f:
                tokens = json.load(f)
            
            token = tokens.get(site_id)
            if token:
                logger.debug(f"Loaded delta token for site {site_id}")
            else:
                logger.debug(f"No delta token found for site {site_id}")
            return token
        except Exception as e:
            logger.error(f"Failed to load delta token for site {site_id}: {e}")
            return None
    
    def _save_delta_token(self, site_id: str, delta_token: str) -> None:
        """
        Save delta token for a site.
        
        Args:
            site_id: SharePoint site ID
            delta_token: Delta token URL to save
        """
        try:
            tokens_file = self._get_delta_tokens_file()
            
            # Load existing tokens
            tokens = {}
            if tokens_file.exists():
                with open(tokens_file, 'r') as f:
                    tokens = json.load(f)
            
            # Update token for this site
            tokens[site_id] = delta_token
            
            # Save back to file
            with open(tokens_file, 'w') as f:
                json.dump(tokens, f, indent=2)
            
            logger.info(f"Saved delta token for site {site_id}")
        except Exception as e:
            logger.error(f"Failed to save delta token for site {site_id}: {e}")
    
    def process_notification(self, notification_data: Dict[str, Any]) -> None:
        """
        Process incoming webhook notification.
        
        Args:
            notification_data: Raw notification data from Microsoft Graph
        """
        try:
            logger.info("Processing webhook notification")
            
            # Extract notification values from the payload
            notifications = notification_data.get('value', [])
            
            if not notifications:
                logger.warning("No notifications found in payload")
                return
            
            for notification in notifications:
                self._process_single_notification(notification)
                
        except Exception as e:
            logger.error(f"Error processing notification: {e}")
    
    def _process_single_notification(self, notification: Dict[str, Any]) -> None:
        """
        Process a single notification from the batch.
        
        Args:
            notification: Individual notification object
        """
        try:
            # Extract key fields from notification
            resource = notification.get('resource', '')
            change_type = notification.get('changeType', '')
            client_state = notification.get('clientState')
            subscription_id = notification.get('subscriptionId')
            timestamp_str = notification.get('subscriptionExpirationDateTime', '')  # Note: This contains timestamp
            
            logger.info(f"Processing notification: changeType={change_type}, resource={resource}")
            logger.debug(f"Full notification: {json.dumps(notification, indent=2)}")
            
            # Validate client state if configured
            expected_client_state = os.getenv('WEBHOOK_CLIENT_STATE')
            if expected_client_state and client_state != expected_client_state:
                logger.warning(f"Invalid client state: expected={expected_client_state}, received={client_state}")
                return
            
            # Extract document information from resource
            document_info = self._parse_resource_path(resource)
            if not document_info:
                logger.warning(f"Could not parse resource path: {resource}")
                return
            
            # Add timestamp to document_info for deletions
            # Note: Graph API doesn't provide exact change timestamp in webhook, using current time in AEST
            document_info['change_timestamp'] = get_aest_now()
            
            # Find corresponding site configuration
            site_config = self._find_site_config(document_info['site_id'])
            if not site_config:
                logger.warning(f"No site configuration found for site_id: {document_info['site_id']}")
                return
            
            # For drive root subscriptions, all changes come as 'updated'
            # We need to determine the actual change type by querying the item
            if change_type == 'updated':
                self._handle_change_notification(document_info, site_config)
            else:
                logger.warning(f"Unexpected change type: {change_type}")
                
        except Exception as e:
            logger.error(f"Error processing single notification: {e}")
    
    def _parse_resource_path(self, resource: str) -> Optional[Dict[str, Any]]:
        """
        Parse Microsoft Graph resource path to extract document information.
        
        Example resources: 
        - "/sites/{site-id}/drives/{drive-id}/items/{item-id}" - Item-level notification
        - "/sites/{site-id}/drive/items/{item-id}" - Item-level notification (default drive)
        - "/sites/{site-id}/drive/root" - Root-level notification (needs delta query)
        
        Args:
            resource: Resource path from notification
            
        Returns:
            Dictionary with site_id, drive_id, item_id or None if parsing fails
        """
        try:
            parts = resource.strip('/').split('/')
            
            if len(parts) < 3:
                logger.warning(f"Resource path too short: {resource}")
                return None
            
            if parts[0] != 'sites':
                logger.warning(f"Resource path doesn't start with 'sites': {resource}")
                return None
            
            # Handle root-level subscription notifications
            # Format: /sites/{site-id}/drive/root
            if len(parts) == 4 and parts[2] == 'drive' and parts[3] == 'root':
                logger.info(f"Root-level notification detected for site: {parts[1]}")
                return {
                    'site_id': parts[1],
                    'drive_id': 'root',
                    'item_id': None,  # Will need delta query to find changed items
                    'resource_path': resource,
                    'is_root_notification': True
                }
            
            # Handle item-level notifications
            if len(parts) >= 5 and parts[-2] == 'items':
                # Handle both formats: /sites/{site_id}/drives/{drive_id}/items/{item_id}
                # and /sites/{site_id}/drive/items/{item_id}
                if len(parts) >= 6 and parts[2] == 'drives':
                    # Full format with specific drive
                    return {
                        'site_id': parts[1],
                        'drive_id': parts[3],
                        'item_id': parts[5],
                        'resource_path': resource,
                        'is_root_notification': False
                    }
                elif len(parts) >= 5 and parts[2] == 'drive':
                    # Default drive format
                    return {
                        'site_id': parts[1],
                        'drive_id': 'root',  # Default drive
                        'item_id': parts[4],
                        'resource_path': resource,
                        'is_root_notification': False
                    }
            
            logger.warning(f"Unexpected resource path format: {resource}")
            return None
            
        except Exception as e:
            logger.error(f"Error parsing resource path '{resource}': {e}")
            return None
    
    def _find_site_config(self, site_id: str) -> Optional[Dict[str, Any]]:
        """
        Find site configuration by site ID.
        
        Args:
            site_id: SharePoint site ID
            
        Returns:
            Site configuration or None if not found
        """
        sites = self.config.get('sites', [])
        
        for site in sites:
            # We need to match by site ID, but config contains URLs
            # We'll need to resolve this by calling Graph API or storing site IDs in config
            # For now, return the first site config as a fallback
            # TODO: Improve site matching logic
            return site
        
        return None
    
    def _resolve_item_id(self, site_id: str, item_id: str, drive_id: str = 'root') -> Optional[str]:
        """
        Resolve item ID - if it looks like a filename, search for the actual item ID.
        
        Args:
            site_id: SharePoint site ID
            item_id: Item ID (might be filename or actual GUID)
            drive_id: Drive ID (default 'root')
            
        Returns:
            Actual item ID (GUID) or None if not found
        """
        # Check if item_id looks like a GUID (36 characters with hyphens)
        import re
        guid_pattern = r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
        
        if re.match(guid_pattern, item_id):
            # It's already a GUID, return as-is
            return item_id
        
        # It's a filename, search for the actual item ID
        # Decode URL encoding (e.g., %20 -> space)
        import urllib.parse
        decoded_filename = urllib.parse.unquote(item_id)
        logger.info(f"Item ID '{item_id}' appears to be a filename, searching for actual item ID...")
        logger.info(f"Decoded filename: '{decoded_filename}'")
        
        try:
            from src.extractors.sharepoint_extractor import SharePointExtractor
            extractor = SharePointExtractor(
                authenticator=self.authenticator,
                enable_content_extraction=False
            )
            
            # Search for the item by name recursively
            def search_recursive(folder_path: str, depth: int = 0) -> Optional[str]:
                if depth > 3:  # Limit recursion depth to avoid infinite loops
                    return None
                
                try:
                    items = extractor.get_folder_items(site_id, folder_path)
                    logger.info(f"Searching in {folder_path}: found {len(items)} items")
                    
                    for item in items:
                        item_name = item.get('name', '')
                        logger.info(f"  - {item_name} ({'folder' if 'folder' in item else 'file'})")
                        
                        if item_name == decoded_filename:
                            actual_item_id = item.get('id')
                            logger.info(f"Found item '{decoded_filename}' with ID: {actual_item_id} in {folder_path}")
                            return actual_item_id
                        
                        # If it's a folder, search recursively
                        if 'folder' in item:
                            folder_name = item.get('name')
                            subfolder_path = f"{folder_path.rstrip('/')}/{folder_name}"
                            logger.info(f"  Searching subfolder: {subfolder_path}")
                            result = search_recursive(subfolder_path, depth + 1)
                            if result:
                                return result
                    
                    return None
                    
                except Exception as e:
                    logger.warning(f"Error searching in {folder_path}: {e}")
                    return None
            
            # First, try to get available drives and search in each one
            try:
                import requests
                token = self.authenticator.get_access_token()
                headers = {'Authorization': f'Bearer {token}'}
                
                # Get site drives
                url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drives"
                response = requests.get(url, headers=headers, timeout=30)
                
                if response.status_code == 200:
                    drives = response.json().get('value', [])
                    logger.info(f"Found {len(drives)} drive(s) to search")
                    
                    for drive in drives:
                        drive_name = drive.get('name', 'Unknown')
                        drive_id = drive.get('id')
                        logger.info(f"Searching in drive: {drive_name} (ID: {drive_id})")
                        
                        # Create a new extractor instance for this specific drive
                        drive_extractor = SharePointExtractor(
                            authenticator=self.authenticator,
                            enable_content_extraction=False
                        )
                        
                        # Search in this drive's root using the drive ID
                        try:
                            # Use the drive-specific API endpoint
                            drive_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/root/children"
                            drive_response = requests.get(drive_url, headers=headers, timeout=30)
                            
                            if drive_response.status_code == 200:
                                drive_items = drive_response.json().get('value', [])
                                logger.info(f"  Drive {drive_name} root: {len(drive_items)} items")
                                
                                for item in drive_items:
                                    item_name = item.get('name', '')
                                    logger.info(f"    - {item_name} ({'folder' if 'folder' in item else 'file'})")
                                    
                                    if item_name == decoded_filename:
                                        actual_item_id = item.get('id')
                                        logger.info(f"Found item '{decoded_filename}' with ID: {actual_item_id} in drive {drive_name}")
                                        return actual_item_id
                                    
                                    # If it's a folder, search recursively in this drive
                                    if 'folder' in item:
                                        folder_name = item.get('name')
                                        folder_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/root:/{folder_name}:/children"
                                        folder_response = requests.get(folder_url, headers=headers, timeout=30)
                                        
                                        if folder_response.status_code == 200:
                                            folder_items = folder_response.json().get('value', [])
                                            logger.info(f"    Searching subfolder {folder_name}: {len(folder_items)} items")
                                            
                                            for folder_item in folder_items:
                                                folder_item_name = folder_item.get('name', '')
                                                logger.info(f"      - {folder_item_name} ({'folder' if 'folder' in folder_item else 'file'})")
                                                
                                                if folder_item_name == decoded_filename:
                                                    actual_item_id = folder_item.get('id')
                                                    logger.info(f"Found item '{decoded_filename}' with ID: {actual_item_id} in drive {drive_name}/{folder_name}")
                                                    return actual_item_id
                            else:
                                logger.warning(f"  Could not access drive {drive_name}: {drive_response.status_code}")
                        except Exception as e:
                            logger.warning(f"  Error searching in drive {drive_name}: {e}")
                else:
                    logger.warning(f"Could not get drives: {response.status_code}")
            except Exception as e:
                logger.warning(f"Error getting drives: {e}")
            
            # Fallback: Start search from root directory
            result = search_recursive("/")
            
            if not result:
                logger.warning(f"Item '{decoded_filename}' not found in any accessible directory")
            
            return result
            
        except Exception as e:
            logger.error(f"Error searching for item '{item_id}': {e}")
            return None

    def _handle_root_notification(self, document_info: Dict[str, Any], site_config: Dict[str, Any]) -> None:
        """
        Handle a root-level notification by using delta query to find changed items.
        
        Args:
            document_info: Contains site_id and drive_id from the notification
            site_config: Configuration for the site
        """
        try:
            site_id = document_info['site_id']
            drive_id = document_info.get('drive_id', 'root')
            
            logger.info(f"Querying delta for site {site_id}, drive {drive_id}")
            
            # Get access token
            access_token = self.authenticator.get_access_token()
            headers = {
                'Authorization': f'Bearer {access_token}',
                'Accept': 'application/json'
            }
            
            # Use delta query to find recent changes
            # Load stored delta token for incremental queries
            stored_delta_token = self._load_delta_token(site_id)
            
            if stored_delta_token:
                # Use stored token for incremental changes only
                delta_url = stored_delta_token
                logger.info(f"Using stored delta token for incremental query: {site_id}")
            else:
                # First-time call - will return all items
                delta_url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drive/root/delta"
                logger.info(f"No stored delta token found, performing full sync for site: {site_id}")
            
            response = requests.get(delta_url, headers=headers)
            
            if response.status_code != 200:
                logger.error(f"Delta query failed: {response.status_code} - {response.text}")
                return
            
            data = response.json()
            items = data.get('value', [])
            
            # Check if this was a full sync or incremental
            is_full_sync = not stored_delta_token
            
            logger.info(f"Delta query returned {len(items)} items ({'full sync' if is_full_sync else 'incremental changes'})")
            
            # For full sync, we don't want to process all items (that would be re-processing everything)
            # Only process items in incremental mode
            if is_full_sync:
                logger.info("Full sync detected - skipping item processing to avoid re-processing all documents")
                # Still save the delta token for future incremental queries
            else:
                logger.info("Processing incremental changes...")
                # Process each changed item
                for item in items:
                    # Check if item was deleted - Microsoft Graph includes deleted items with a 'deleted' property
                    if 'deleted' in item:
                        item_id = item.get('id')
                        name = item.get('name', 'Unknown')
                        logger.info(f"Processing deleted file: {name} (ID: {item_id})")
                        
                        # Create document_info for deleted item
                        item_document_info = {
                            'site_id': site_id,
                            'drive_id': drive_id,
                            'item_id': item_id,
                            'resource_path': f"/sites/{site_id}/drive/items/{item_id}",
                            'is_root_notification': False,
                            'change_timestamp': document_info.get('change_timestamp')
                        }
                        
                        # Process as deletion
                        self.document_processor.process_deleted_document(
                            site_config=site_config,
                            document_info=item_document_info
                        )
                    elif 'file' in item:  # Only process files, not folders
                        item_id = item.get('id')
                        name = item.get('name', 'Unknown')
                        modified = item.get('lastModifiedDateTime')
                        
                        # Skip unsupported file types
                        from src.extractors.sharepoint_extractor import SharePointExtractor
                        if SharePointExtractor.should_skip_file(name):
                            logger.info(f"Skipping unsupported file type: {name}")
                            continue
                        
                        logger.info(f"Processing changed file: {name} (ID: {item_id}, Modified: {modified})")
                        
                        # Create document_info for this specific item
                        item_document_info = {
                            'site_id': site_id,
                            'drive_id': drive_id,
                            'item_id': item_id,
                            'resource_path': f"/sites/{site_id}/drive/items/{item_id}",
                            'is_root_notification': False,
                            'change_timestamp': document_info.get('change_timestamp')
                        }
                        
                        # Process this specific item as an update (since root notifications only send 'updated')
                        # The document processor will handle determining if it's new or updated
                        self.document_processor.process_updated_document(
                            site_config=site_config,
                            document_info=item_document_info
                        )
            
            # Store deltaLink for next incremental query
            delta_link = data.get('@odata.deltaLink')
            if delta_link:
                self._save_delta_token(site_id, delta_link)
                logger.info(f"Stored delta token for future incremental queries: {site_id}")
            else:
                logger.warning(f"No delta link received in response for site: {site_id}")
                
        except Exception as e:
            logger.error(f"Error handling root notification: {e}")
    
    def _handle_change_notification(self, document_info: Dict[str, Any], site_config: Dict[str, Any]) -> None:
        """
        Handle a change notification where we need to determine the actual change type.
        Since drive root subscriptions only support 'updated' changeType, we need to
        query the item to determine if it's a create, update, or delete.
        """
        # Check if this is a root-level notification
        if document_info.get('is_root_notification'):
            logger.info("Handling root-level notification - using delta query to find changes")
            self._handle_root_notification(document_info, site_config)
            return
            
        logger.info(f"Handling change notification for item: {document_info['item_id']}")
        
        try:
            # Resolve the actual item ID if needed
            actual_item_id = self._resolve_item_id(
                document_info['site_id'], 
                document_info['item_id'], 
                document_info.get('drive_id', 'root')
            )
            
            if not actual_item_id:
                logger.warning(f"Could not resolve item ID for: {document_info['item_id']}")
                logger.info(f"Proceeding with filename as item ID for notification processing")
                # Use the original filename-based ID for processing
                actual_item_id = document_info['item_id']
                logger.info(f"Using filename-based ID: {actual_item_id}")
            else:
                logger.info(f"Successfully resolved item ID: {actual_item_id}")
            
            # Update document_info with the actual item ID
            document_info['item_id'] = actual_item_id
            logger.info(f"Continuing with document processing for item: {document_info['item_id']}")
            
            # Try to get the item from SharePoint
            from src.extractors.sharepoint_extractor import SharePointExtractor
            extractor = SharePointExtractor(
                authenticator=self.authenticator,
                enable_content_extraction=False  # Just check existence first
            )
            
            # Attempt to get item metadata
            item_exists = False
            item_metadata = None
            
            try:
                # Try to get basic item info
                url = f"https://graph.microsoft.com/v1.0/sites/{document_info['site_id']}/drive/items/{document_info['item_id']}"
                headers = {
                    'Authorization': f'Bearer {self.authenticator.get_access_token()}'
                }
                import requests
                response = requests.get(url, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    item_exists = True
                    item_metadata = response.json()
                elif response.status_code == 404:
                    item_exists = False
                else:
                    logger.warning(f"Unexpected status code {response.status_code} when checking item existence")
                    # Assume it's an update if we can't determine
                    self._handle_document_updated(document_info, site_config)
                    return
                    
            except Exception as e:
                logger.error(f"Error checking item existence: {e}")
                # Default to update if we can't determine
                self._handle_document_updated(document_info, site_config)
                return
            
            if not item_exists:
                # Item doesn't exist - it was deleted
                logger.info(f"Item {document_info['item_id']} no longer exists - treating as deletion")
                self._handle_document_deleted(document_info, site_config)
            else:
                # Item exists - check if it's new or updated
                # We can check the created and modified timestamps
                if item_metadata:
                    created_time = item_metadata.get('createdDateTime', '')
                    modified_time = item_metadata.get('lastModifiedDateTime', '')
                    
                    # If created and modified times are very close (within 5 seconds), likely a new file
                    if created_time and modified_time:
                        try:
                            # Parse SharePoint timestamps (UTC) and convert to AEST for comparison
                            created_dt = parse_sharepoint_timestamp(created_time)
                            modified_dt = parse_sharepoint_timestamp(modified_time)
                            time_diff = (modified_dt - created_dt).total_seconds()
                            
                            if time_diff < 5:  # Created and modified within 5 seconds
                                logger.info(f"Item appears to be newly created (created and modified within 5s)")
                                self._handle_document_created(document_info, site_config)
                            else:
                                logger.info(f"Item appears to be updated (modified {time_diff}s after creation)")
                                self._handle_document_updated(document_info, site_config)
                        except Exception as e:
                            logger.warning(f"Could not parse timestamps: {e}")
                            # Default to update
                            self._handle_document_updated(document_info, site_config)
                    else:
                        # Can't determine from timestamps, treat as update
                        self._handle_document_updated(document_info, site_config)
                else:
                    # No metadata available, treat as update
                    self._handle_document_updated(document_info, site_config)
                    
        except Exception as e:
            logger.error(f"Error handling change notification: {e}")
    
    def _handle_document_created(self, document_info: Dict[str, Any], site_config: Dict[str, Any]) -> None:
        """Handle document creation notification."""
        logger.info(f"Handling document creation: {document_info['item_id']}")
        
        try:
            self.document_processor.process_created_document(
                site_config=site_config,
                document_info=document_info
            )
        except Exception as e:
            logger.error(f"Failed to process created document: {e}")
    
    def _handle_document_updated(self, document_info: Dict[str, Any], site_config: Dict[str, Any]) -> None:
        """Handle document update notification."""
        logger.info(f"Handling document update: {document_info['item_id']}")
        
        try:
            self.document_processor.process_updated_document(
                site_config=site_config,
                document_info=document_info
            )
        except Exception as e:
            logger.error(f"Failed to process updated document: {e}")
    
    def _handle_document_deleted(self, document_info: Dict[str, Any], site_config: Dict[str, Any]) -> None:
        """Handle document deletion notification."""
        logger.info(f"Handling document deletion: {document_info['item_id']}")
        
        try:
            # Pass the timestamp from notification for deletion
            self.document_processor.process_deleted_document(
                site_config=site_config,
                document_info=document_info
            )
        except Exception as e:
            logger.error(f"Failed to process deleted document: {e}")


def main():
    """Main entry point for testing notification handler."""
    # Example notification for testing
    sample_notification = {
        "value": [
            {
                "changeType": "created",
                "clientState": "test-state",
                "resource": "/sites/site123/drives/drive456/items/item789",
                "subscriptionId": "sub123",
                "subscriptionExpirationDateTime": "2024-01-01T00:00:00Z"
            }
        ]
    }
    
    handler = NotificationHandler()
    handler.process_notification(sample_notification)


if __name__ == '__main__':
    main()