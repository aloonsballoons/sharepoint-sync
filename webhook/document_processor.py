#!/usr/bin/env python3
"""
Document processor for handling individual document changes from webhook notifications.
"""

import logging
import sys
from typing import Dict, Any, Optional
from pathlib import Path

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from src.extractors.sharepoint_extractor import SharePointExtractor
from src.database.document_operations import DocumentOperations

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DocumentProcessor:
    """Processes individual document changes triggered by webhook notifications."""
    
    def __init__(self, authenticator, config: Dict[str, Any]):
        """
        Initialize document processor.
        
        Args:
            authenticator: GraphAuthenticator instance for API access
            config: Sites configuration dictionary
        """
        self.authenticator = authenticator
        self.config = config
        
        # Initialize SharePoint extractor
        self.extractor = SharePointExtractor(
            authenticator=authenticator,
            enable_content_extraction=True,
            config=config
        )
        
        # Initialize database operations
        self.db_operations = DocumentOperations()
        
        logger.info("Document processor initialized")
    
    def process_created_document(self, site_config: Dict[str, Any], 
                               document_info: Dict[str, Any]) -> bool:
        """
        Process a newly created document.
        
        Args:
            site_config: Site configuration dictionary
            document_info: Document information from notification
            
        Returns:
            True if processing successful, False otherwise
        """
        logger.info(f"Processing created document: {document_info['item_id']}")
        
        try:
            # Check if item_id looks like a filename rather than a SharePoint item ID
            import re
            # SharePoint item IDs are base64-encoded strings, typically 26-32 characters
            # Pattern: starts with alphanumeric, contains only base64 characters
            sharepoint_id_pattern = r'^[A-Za-z0-9][A-Za-z0-9+/=]{20,35}$'
            
            if not re.match(sharepoint_id_pattern, document_info['item_id']):
                # Additional check: if it contains file extension patterns, it's likely a filename
                if '.' in document_info['item_id'] and len(document_info['item_id']) < 50:
                    logger.warning(f"Item ID '{document_info['item_id']}' appears to be a filename, not a SharePoint item ID")
                    logger.info(f"Skipping extraction for filename-based notification. Real SharePoint notifications will have proper item IDs.")
                    return True  # Return success as this is expected behavior for test notifications
            
            # Extract the document using SharePoint API
            document_data = self.extractor.extract_single_document_by_id(
                site_id=document_info['site_id'],
                item_id=document_info['item_id']
            )
            
            if not document_data:
                logger.error(f"Failed to extract document data for item: {document_info['item_id']}")
                return False
            
            # Get table configuration
            table_config = self._get_table_config(site_config)
            if not table_config:
                logger.error("No table configuration found for site")
                return False
            
            table_name = table_config['target_table']
            
            # Insert document into database
            success = self.db_operations.insert_single_document(
                table_name=table_name,
                document=document_data,
                site_name=site_config.get('name', 'Unknown'),
                site_url=site_config.get('url', '')
            )
            
            if success:
                logger.info(f"Successfully processed created document: {document_info['item_id']}")
            else:
                logger.error(f"Failed to insert created document: {document_info['item_id']}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error processing created document: {e}")
            return False
    
    def process_updated_document(self, site_config: Dict[str, Any], 
                               document_info: Dict[str, Any]) -> bool:
        """
        Process an updated document.
        
        Args:
            site_config: Site configuration dictionary
            document_info: Document information from notification
            
        Returns:
            True if processing successful, False otherwise
        """
        logger.info(f"Processing updated document: {document_info['item_id']}")
        
        try:
            # Check if item_id looks like a filename rather than a SharePoint item ID
            import re
            # SharePoint item IDs are base64-encoded strings, typically 26-32 characters
            # Pattern: starts with alphanumeric, contains only base64 characters
            sharepoint_id_pattern = r'^[A-Za-z0-9][A-Za-z0-9+/=]{20,35}$'
            
            if not re.match(sharepoint_id_pattern, document_info['item_id']):
                # Additional check: if it contains file extension patterns, it's likely a filename
                if '.' in document_info['item_id'] and len(document_info['item_id']) < 50:
                    logger.warning(f"Item ID '{document_info['item_id']}' appears to be a filename, not a SharePoint item ID")
                    logger.info(f"Skipping extraction for filename-based notification. Real SharePoint notifications will have proper item IDs.")
                    return True  # Return success as this is expected behavior for test notifications
            
            # Extract the updated document using SharePoint API
            document_data = self.extractor.extract_single_document_by_id(
                site_id=document_info['site_id'],
                item_id=document_info['item_id']
            )
            
            if not document_data:
                logger.error(f"Failed to extract updated document data for item: {document_info['item_id']}")
                return False
            
            # Get table configuration
            table_config = self._get_table_config(site_config)
            if not table_config:
                logger.error("No table configuration found for site")
                return False
            
            table_name = table_config['target_table']
            document_id = document_data.get('document_id')
            
            if not document_id:
                logger.error("No document_id found in extracted data")
                return False
            
            # Try to update existing document first
            success = self.db_operations.update_document_by_id(
                table_name=table_name,
                document_id=document_id,
                document=document_data
            )
            
            # If update failed (document doesn't exist), insert as new document
            if not success:
                logger.info(f"Document not found for update, inserting as new: {document_id}")
                success = self.db_operations.insert_single_document(
                    table_name=table_name,
                    document=document_data,
                    site_name=site_config.get('name', 'Unknown'),
                    site_url=site_config.get('url', '')
                )
            
            if success:
                logger.info(f"Successfully processed updated document: {document_info['item_id']}")
            else:
                logger.error(f"Failed to update document: {document_info['item_id']}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error processing updated document: {e}")
            return False
    
    def process_deleted_document(self, site_config: Dict[str, Any], 
                               document_info: Dict[str, Any]) -> bool:
        """
        Process a deleted document.
        
        Args:
            site_config: Site configuration dictionary
            document_info: Document information from notification (includes change_timestamp)
            
        Returns:
            True if processing successful, False otherwise
        """
        logger.info(f"Processing deleted document: {document_info['item_id']}")
        
        try:
            # Check if item_id looks like a filename rather than a SharePoint item ID
            import re
            # SharePoint item IDs are base64-encoded strings, typically 26-32 characters
            # Pattern: starts with alphanumeric, contains only base64 characters
            sharepoint_id_pattern = r'^[A-Za-z0-9][A-Za-z0-9+/=]{20,35}$'
            
            if not re.match(sharepoint_id_pattern, document_info['item_id']):
                # Additional check: if it contains file extension patterns, it's likely a filename
                if '.' in document_info['item_id'] and len(document_info['item_id']) < 50:
                    logger.warning(f"Item ID '{document_info['item_id']}' appears to be a filename, not a SharePoint item ID")
                    logger.info(f"Skipping deletion for filename-based notification. Real SharePoint notifications will have proper item IDs.")
                    return True  # Return success as this is expected behavior for test notifications
            
            # Use the item_id as document_id for deletion
            # No API call needed since document is already deleted
            document_id = document_info['item_id']
            deletion_timestamp = document_info.get('change_timestamp')
            
            logger.info(f"Using item_id as document_id for deleted document: {document_id}")
            if deletion_timestamp:
                logger.info(f"Using deletion timestamp: {deletion_timestamp}")
            
            # Get table configuration
            table_config = self._get_table_config(site_config)
            if not table_config:
                logger.error("No table configuration found for site")
                return False
            
            table_name = table_config['target_table']
            
            # Soft delete the document with the notification timestamp
            success = self.db_operations.soft_delete_document(
                table_name=table_name,
                document_id=document_id,
                deleted_at=deletion_timestamp
            )
            
            if success:
                logger.info(f"Successfully processed deleted document: {document_info['item_id']}")
            else:
                logger.warning(f"Document not found for deletion or already deleted: {document_info['item_id']}")
                # For deletions, we consider "not found" as success since the goal is achieved
                success = True
            
            return success
            
        except Exception as e:
            logger.error(f"Error processing deleted document: {e}")
            return False
    
    def _get_table_config(self, site_config: Dict[str, Any]) -> Optional[Dict[str, str]]:
        """
        Get table configuration for a site.
        
        Args:
            site_config: Site configuration dictionary
            
        Returns:
            Table configuration or None if not found
        """
        # Check for site-specific table config
        table_config = site_config.get('table_config')
        
        if not table_config:
            # Fall back to global table config
            table_config = self.config.get('table_config')
        
        if not table_config or not table_config.get('target_table'):
            logger.error("No valid table configuration found")
            return None
        
        return table_config
    
    def test_extraction(self, site_id: str, item_id: str) -> Optional[Dict[str, Any]]:
        """
        Test document extraction for debugging purposes.
        
        Args:
            site_id: SharePoint site ID
            item_id: SharePoint item ID
            
        Returns:
            Extracted document data or None
        """
        logger.info(f"Testing extraction for site_id: {site_id}, item_id: {item_id}")
        
        try:
            document_data = self.extractor.extract_single_document_by_id(
                site_id=site_id,
                item_id=item_id
            )
            
            if document_data:
                logger.info(f"Successfully extracted document: {document_data.get('title', 'Unknown')}")
                logger.debug(f"Document data: {document_data}")
            else:
                logger.warning("No document data extracted")
            
            return document_data
            
        except Exception as e:
            logger.error(f"Error during test extraction: {e}")
            return None


def main():
    """Test the document processor."""
    import json
    from src.auth.graph_auth import GraphAuthenticator
    
    # Load test configuration
    config = {
        "sites": [
            {
                "name": "Test Site",
                "url": "https://test.sharepoint.com/sites/test",
                "table_config": {
                    "target_table": "test_documents"
                }
            }
        ]
    }
    
    # Initialize authenticator (would need real credentials)
    authenticator = GraphAuthenticator(
        tenant_id="test-tenant",
        client_id="test-client", 
        client_secret="test-secret"
    )
    
    # Initialize processor
    processor = DocumentProcessor(authenticator=authenticator, config=config)
    
    # Test document info
    document_info = {
        'site_id': 'test-site-123',
        'drive_id': 'test-drive-456',
        'item_id': 'test-item-789'
    }
    
    site_config = config['sites'][0]
    
    print("Testing document processor...")
    print("Note: This test requires valid authentication credentials and SharePoint access")
    
    # These would fail without real credentials, but demonstrate the interface
    try:
        processor.process_created_document(site_config, document_info)
    except Exception as e:
        print(f"Expected error (no real credentials): {e}")


if __name__ == '__main__':
    main()