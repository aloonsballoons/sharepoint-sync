#!/usr/bin/env python3
"""
Webhook server to receive Microsoft Graph API notifications for SharePoint document changes.
"""

import json
import logging
import os
import sys
import threading
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from webhook.notification_handler import NotificationHandler

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class WebhookHandler(BaseHTTPRequestHandler):
    """Handle incoming webhook requests from Microsoft Graph API."""
    
    def __init__(self, *args, notification_handler=None, **kwargs):
        self.notification_handler = notification_handler
        super().__init__(*args, **kwargs)
    
    def do_GET(self):
        """Handle GET requests for subscription validation and health checks."""
        try:
            parsed_url = urlparse(self.path)
            query_params = parse_qs(parsed_url.query)
            
            # Health check endpoint
            if self.path == '/health':
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                health_data = {
                    'status': 'healthy',
                    'timestamp': datetime.now().isoformat(),
                    'service': 'sharepoint-webhook'
                }
                self.wfile.write(json.dumps(health_data).encode('utf-8'))
                return
            
            # Microsoft Graph sends a validation token in the query parameters
            validation_token = query_params.get('validationToken', [None])[0]
            
            if validation_token:
                logger.info("Received subscription validation request")
                
                # Respond with the validation token as plain text
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(validation_token.encode('utf-8'))
                
                logger.info("Subscription validation response sent")
            else:
                self.send_response(400)
                self.end_headers()
                logger.warning("GET request received without validation token")
                
        except Exception as e:
            logger.error(f"Error handling GET request: {e}")
            self.send_response(500)
            self.end_headers()
    
    def do_POST(self):
        """Handle POST requests containing notification data."""
        logger.info(f"POST request received: {self.path}")
        logger.info(f"Headers: {dict(self.headers)}")
        
        try:
            # First check if this is a validation request (Microsoft sometimes sends validation as POST)
            parsed_url = urlparse(self.path)
            query_params = parse_qs(parsed_url.query)
            validation_token = query_params.get('validationToken', [None])[0]
            
            if validation_token:
                logger.info("Received subscription validation request via POST")
                
                # Respond with the validation token as plain text
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(validation_token.encode('utf-8'))
                
                logger.info("Subscription validation response sent")
                return
            
            # Not a validation request, process as notification
            # Read the request body
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length > 0:
                post_data = self.rfile.read(content_length)
                
                try:
                    notification_data = json.loads(post_data.decode('utf-8'))
                    logger.info("Received notification from Microsoft Graph")
                    logger.debug(f"Notification data: {json.dumps(notification_data, indent=2)}")
                    
                    # Respond with 202 Accepted IMMEDIATELY
                    # Microsoft Graph expects a quick response
                    self.send_response(202)
                    self.end_headers()
                    
                    # Process the notification AFTER responding
                    # This prevents timeout/broken pipe errors
                    if self.notification_handler:
                        # Process in a separate thread to avoid blocking
                        import threading
                        processing_thread = threading.Thread(
                            target=self.notification_handler.process_notification,
                            args=(notification_data,),
                            daemon=True
                        )
                        processing_thread.start()
                        logger.info("Notification processing started in background")
                    else:
                        logger.warning("No notification handler configured")
                    
                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON in notification: {e}")
                    self.send_response(400)
                    self.end_headers()
            else:
                logger.warning("Received POST request with no content and no validation token")
                self.send_response(400)
                self.end_headers()
                
        except Exception as e:
            logger.error(f"Error handling POST request: {e}")
            self.send_response(500)
            self.end_headers()
    
    def log_message(self, format_str, *args):
        """Override to use our logger instead of stderr."""
        logger.info(f"{self.client_address[0]} - {format_str % args}")


class WebhookServer:
    """HTTP server for receiving Microsoft Graph webhook notifications."""
    
    def __init__(self, host='localhost', port=8000):
        """
        Initialize webhook server.
        
        Args:
            host: Host to bind server to
            port: Port to listen on
        """
        self.host = host
        self.port = port
        self.server = None
        self.notification_handler = None
        
        logger.info(f"Webhook server initialized on {self.host}:{self.port}")
    
    def set_notification_handler(self, handler):
        """Set the notification handler for processing webhooks."""
        self.notification_handler = handler
        logger.info("Notification handler configured")
    
    def start(self):
        """Start the webhook server."""
        try:
            # Create a handler class with the notification handler
            def make_handler(*args, **kwargs):
                return WebhookHandler(*args, notification_handler=self.notification_handler, **kwargs)
            
            self.server = HTTPServer((self.host, self.port), make_handler)
            logger.info(f"Webhook server starting on http://{self.host}:{self.port}")
            
            # Start server in a separate thread to allow graceful shutdown
            server_thread = threading.Thread(target=self.server.serve_forever)
            server_thread.daemon = True
            server_thread.start()
            
            logger.info("Webhook server started successfully")
            return server_thread
            
        except Exception as e:
            logger.error(f"Failed to start webhook server: {e}")
            raise
    
    def stop(self):
        """Stop the webhook server."""
        if self.server:
            logger.info("Stopping webhook server...")
            self.server.shutdown()
            self.server.server_close()
            logger.info("Webhook server stopped")
    
    def get_webhook_url(self):
        """Get the full webhook URL for subscription creation."""
        return f"http://{self.host}:{self.port}/webhook"


def main():
    """Main entry point for running the webhook server."""
    import argparse
    
    parser = argparse.ArgumentParser(description='SharePoint webhook notification server')
    parser.add_argument('--host', default='localhost', help='Host to bind to')
    parser.add_argument('--port', type=int, default=8000, help='Port to listen on')
    parser.add_argument('--config', default='config/sites_config.json', 
                       help='Path to sites configuration file')
    
    args = parser.parse_args()
    
    try:
        # Initialize notification handler
        handler = NotificationHandler(config_path=args.config)
        
        # Create and configure server
        server = WebhookServer(host=args.host, port=args.port)
        server.set_notification_handler(handler)
        
        # Start server
        server_thread = server.start()
        
        logger.info("Webhook server is running. Press Ctrl+C to stop.")
        
        try:
            # Keep the main thread alive
            server_thread.join()
        except KeyboardInterrupt:
            logger.info("Shutdown signal received")
        finally:
            server.stop()
            
    except Exception as e:
        logger.error(f"Server startup failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()