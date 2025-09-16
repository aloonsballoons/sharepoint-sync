"""
Rate limiting monitoring and statistics.

This module provides monitoring and reporting for all rate-limited clients
across the application, allowing for observability and debugging.
"""

from typing import Dict, Any, List
from datetime import datetime
import logging

from .rate_limiter import graph_client, mistral_client, supabase_client

logger = logging.getLogger(__name__)

class RateLimitMonitor:
    """Monitors rate limiting across all clients."""
    
    @staticmethod
    def get_all_stats() -> Dict[str, Any]:
        """
        Get comprehensive rate limiting statistics for all clients.
        
        Returns:
            Dictionary with statistics for all rate-limited clients
        """
        stats = {
            'timestamp': datetime.now().isoformat(),
            'clients': {
                'microsoft_graph': graph_client.get_stats(),
                'mistral_ocr': mistral_client.get_stats(),
                'supabase': supabase_client.get_stats()
            }
        }
        
        # Add summary statistics
        stats['summary'] = RateLimitMonitor._calculate_summary(stats['clients'])
        
        return stats
    
    @staticmethod
    def _calculate_summary(client_stats: Dict[str, Dict]) -> Dict[str, Any]:
        """Calculate summary statistics across all clients."""
        total_requests = sum(client['total_requests'] for client in client_stats.values())
        total_successful = sum(client['successful_requests'] for client in client_stats.values())
        total_failed = sum(client['failed_requests'] for client in client_stats.values())
        total_rate_limited = sum(client['rate_limited_requests'] for client in client_stats.values())
        
        # Find clients with circuit breakers open
        unhealthy_clients = [
            name for name, stats in client_stats.items() 
            if stats['circuit_breaker_state'] == 'open'
        ]
        
        # Find clients with high failure rates
        high_failure_clients = [
            name for name, stats in client_stats.items()
            if stats['total_requests'] > 0 and (stats['failed_requests'] / stats['total_requests']) > 0.1
        ]
        
        return {
            'total_requests': total_requests,
            'total_successful': total_successful,
            'total_failed': total_failed,
            'total_rate_limited': total_rate_limited,
            'overall_success_rate': (total_successful / max(1, total_requests)) * 100,
            'unhealthy_clients': unhealthy_clients,
            'high_failure_clients': high_failure_clients,
            'active_clients': len([c for c in client_stats.values() if c['total_requests'] > 0])
        }
    
    @staticmethod
    def get_health_status() -> Dict[str, Any]:
        """
        Get overall health status of rate-limited clients.
        
        Returns:
            Health status dictionary
        """
        stats = RateLimitMonitor.get_all_stats()
        summary = stats['summary']
        
        # Determine overall health
        health = 'healthy'
        issues = []
        
        if summary['unhealthy_clients']:
            health = 'degraded'
            issues.append(f"Circuit breakers open: {', '.join(summary['unhealthy_clients'])}")
        
        if summary['high_failure_clients']:
            if health == 'healthy':
                health = 'degraded'
            issues.append(f"High failure rates: {', '.join(summary['high_failure_clients'])}")
        
        if summary['overall_success_rate'] < 90:
            health = 'unhealthy'
            issues.append(f"Low success rate: {summary['overall_success_rate']:.1f}%")
        
        if summary['total_rate_limited'] > summary['total_requests'] * 0.1:
            if health == 'healthy':
                health = 'degraded'
            issues.append(f"High rate limiting: {summary['total_rate_limited']} requests")
        
        return {
            'status': health,
            'issues': issues,
            'timestamp': stats['timestamp'],
            'summary': summary
        }
    
    @staticmethod
    def log_stats():
        """Log current rate limiting statistics."""
        stats = RateLimitMonitor.get_all_stats()
        summary = stats['summary']
        
        logger.info(f"Rate Limit Stats - Total: {summary['total_requests']}, "
                   f"Success: {summary['overall_success_rate']:.1f}%, "
                   f"Failed: {summary['total_failed']}, "
                   f"Rate Limited: {summary['total_rate_limited']}")
        
        for name, client_stats in stats['clients'].items():
            if client_stats['total_requests'] > 0:
                logger.info(f"  {name}: {client_stats['total_requests']} requests, "
                           f"{client_stats['success_rate']:.1f}% success, "
                           f"circuit: {client_stats['circuit_breaker_state']}")
    
    @staticmethod
    def get_recommendations() -> List[str]:
        """
        Get recommendations based on current rate limiting statistics.
        
        Returns:
            List of recommendations
        """
        health = RateLimitMonitor.get_health_status()
        recommendations = []
        
        if health['summary']['unhealthy_clients']:
            recommendations.append(
                "Circuit breakers are open - check service connectivity and authentication"
            )
        
        if health['summary']['overall_success_rate'] < 95:
            recommendations.append(
                "Low success rate detected - consider reducing request frequency"
            )
        
        if health['summary']['total_rate_limited'] > 0:
            recommendations.append(
                "Rate limiting detected - requests are being throttled, consider increasing delays"
            )
        
        # Check individual client performance
        stats = RateLimitMonitor.get_all_stats()
        for name, client_stats in stats['clients'].items():
            if client_stats['consecutive_failures'] > 3:
                recommendations.append(
                    f"{name} client has {client_stats['consecutive_failures']} consecutive failures"
                )
            
            if client_stats['rate_limited_requests'] > client_stats['total_requests'] * 0.2:
                recommendations.append(
                    f"{name} client is being rate limited frequently - reduce request rate"
                )
        
        if not recommendations:
            recommendations.append("All rate limiting clients are operating normally")
        
        return recommendations

def create_monitoring_endpoint():
    """
    Create Flask endpoint for monitoring rate limits.
    Can be added to existing Flask apps.
    """
    from flask import Blueprint, jsonify
    
    monitor_bp = Blueprint('rate_limit_monitor', __name__)
    
    @monitor_bp.route('/rate-limits/stats')
    def get_stats():
        """Get all rate limiting statistics."""
        return jsonify(RateLimitMonitor.get_all_stats())
    
    @monitor_bp.route('/rate-limits/health')
    def get_health():
        """Get rate limiting health status."""
        return jsonify(RateLimitMonitor.get_health_status())
    
    @monitor_bp.route('/rate-limits/recommendations')
    def get_recommendations():
        """Get optimization recommendations."""
        return jsonify({
            'recommendations': RateLimitMonitor.get_recommendations(),
            'timestamp': datetime.now().isoformat()
        })
    
    return monitor_bp