"""
Rate limiting and throttling utilities for API calls.

This module provides comprehensive rate limiting, exponential backoff,
circuit breaker patterns, and request queuing for robust API handling.
"""

import time
import asyncio
import threading
from typing import Dict, Any, Optional, Callable, Union
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import requests
from functools import wraps


class RateLimitError(Exception):
    """Exception raised when rate limit is exceeded."""
    pass


class CircuitBreakerError(Exception):
    """Exception raised when circuit breaker is open."""
    pass

class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open" # Testing if service recovered

@dataclass
class RateLimitConfig:
    """Configuration for rate limiting."""
    requests_per_second: float = 10.0
    requests_per_minute: float = 600.0
    requests_per_hour: float = 36000.0
    burst_size: int = 20  # Allow short bursts
    
    # Retry configuration
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    
    # Circuit breaker configuration
    failure_threshold: int = 5
    recovery_timeout: float = 30.0
    half_open_max_calls: int = 3

@dataclass
class RequestStats:
    """Statistics for request tracking."""
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    rate_limited_requests: int = 0
    last_request_time: float = 0
    last_success_time: float = 0
    consecutive_failures: int = 0
    
    def success(self):
        """Record a successful request."""
        self.total_requests += 1
        self.successful_requests += 1
        self.consecutive_failures = 0
        self.last_request_time = time.time()
        self.last_success_time = time.time()
    
    def failure(self):
        """Record a failed request."""
        self.total_requests += 1
        self.failed_requests += 1
        self.consecutive_failures += 1
        self.last_request_time = time.time()
    
    def rate_limited(self):
        """Record a rate limited request."""
        self.rate_limited_requests += 1

class TokenBucket:
    """Token bucket algorithm for rate limiting."""
    
    def __init__(self, rate: float, capacity: int):
        """
        Initialize token bucket.
        
        Args:
            rate: Tokens per second
            capacity: Maximum tokens in bucket
        """
        self.rate = rate
        self.capacity = capacity
        self.tokens = capacity
        self.last_update = time.time()
        self.lock = threading.Lock()
    
    def consume(self, tokens: int = 1) -> bool:
        """
        Try to consume tokens from bucket.
        
        Args:
            tokens: Number of tokens to consume
            
        Returns:
            True if tokens were consumed, False if not enough available
        """
        with self.lock:
            now = time.time()
            time_passed = now - self.last_update
            
            # Add tokens based on time passed
            self.tokens = min(self.capacity, self.tokens + time_passed * self.rate)
            self.last_update = now
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            
            return False
    
    def wait_time(self, tokens: int = 1) -> float:
        """
        Calculate wait time needed to get enough tokens.
        
        Args:
            tokens: Number of tokens needed
            
        Returns:
            Wait time in seconds
        """
        with self.lock:
            if self.tokens >= tokens:
                return 0.0
            
            tokens_needed = tokens - self.tokens
            return tokens_needed / self.rate

class CircuitBreaker:
    """Circuit breaker pattern for failing services."""
    
    def __init__(self, config: RateLimitConfig):
        """
        Initialize circuit breaker.
        
        Args:
            config: Rate limit configuration
        """
        self.config = config
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0
        self.half_open_calls = 0
        self.lock = threading.Lock()
    
    def can_execute(self) -> bool:
        """Check if request can be executed."""
        with self.lock:
            if self.state == CircuitState.CLOSED:
                return True
            
            elif self.state == CircuitState.OPEN:
                # Check if recovery timeout has passed
                if time.time() - self.last_failure_time > self.config.recovery_timeout:
                    self.state = CircuitState.HALF_OPEN
                    self.half_open_calls = 0
                    print("Circuit breaker moved to HALF_OPEN state")
                    return True
                return False
            
            elif self.state == CircuitState.HALF_OPEN:
                return self.half_open_calls < self.config.half_open_max_calls
            
            return False
    
    def record_success(self):
        """Record successful request."""
        with self.lock:
            if self.state == CircuitState.HALF_OPEN:
                self.half_open_calls += 1
                if self.half_open_calls >= self.config.half_open_max_calls:
                    self.state = CircuitState.CLOSED
                    self.failure_count = 0
                    print("Circuit breaker moved to CLOSED state (recovered)")
            
            elif self.state == CircuitState.CLOSED:
                self.failure_count = max(0, self.failure_count - 1)
    
    def record_failure(self):
        """Record failed request."""
        with self.lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.state == CircuitState.HALF_OPEN:
                self.state = CircuitState.OPEN
                print("WARNING:", "Circuit breaker moved to OPEN state (still failing)")
            
            elif (self.state == CircuitState.CLOSED and 
                  self.failure_count >= self.config.failure_threshold):
                self.state = CircuitState.OPEN
                print("WARNING:", f"Circuit breaker OPENED after {self.failure_count} failures")

class RateLimitedClient:
    """HTTP client with comprehensive rate limiting."""
    
    def __init__(self, 
                 name: str = "default",
                 config: Optional[RateLimitConfig] = None,
                 session: Optional[requests.Session] = None):
        """
        Initialize rate limited client.
        
        Args:
            name: Client name for logging
            config: Rate limit configuration
            session: Optional requests session
        """
        self.name = name
        self.config = config or RateLimitConfig()
        self.session = session or requests.Session()
        
        # Rate limiting components
        self.second_bucket = TokenBucket(self.config.requests_per_second, self.config.burst_size)
        self.minute_bucket = TokenBucket(self.config.requests_per_minute / 60, int(self.config.requests_per_minute))
        self.hour_bucket = TokenBucket(self.config.requests_per_hour / 3600, int(self.config.requests_per_hour))
        
        self.circuit_breaker = CircuitBreaker(self.config)
        self.stats = RequestStats()
        
        print(f"Initialized rate limited client '{name}' with {self.config.requests_per_second} req/s")
    
    def _wait_for_capacity(self):
        """Wait until we have capacity for a request."""
        buckets = [
            ("second", self.second_bucket),
            ("minute", self.minute_bucket), 
            ("hour", self.hour_bucket)
        ]
        
        max_wait = 0
        for name, bucket in buckets:
            if not bucket.consume():
                wait_time = bucket.wait_time()
                max_wait = max(max_wait, wait_time)
                print(f"{self.name}: Rate limited by {name} bucket, waiting {wait_time:.2f}s")
        
        if max_wait > 0:
            self.stats.rate_limited()
            time.sleep(min(max_wait, self.config.max_delay))
    
    def _extract_retry_after(self, response: requests.Response) -> float:
        """Extract Retry-After header value."""
        retry_after = response.headers.get('Retry-After')
        if retry_after:
            try:
                # Can be seconds or HTTP date
                return float(retry_after)
            except ValueError:
                # Try parsing as HTTP date
                try:
                    from email.utils import parsedate_to_datetime
                    retry_date = parsedate_to_datetime(retry_after)
                    return (retry_date - datetime.now()).total_seconds()
                except:
                    pass
        return 0
    
    def _calculate_backoff_delay(self, attempt: int, base_delay: Optional[float] = None) -> float:
        """Calculate exponential backoff delay."""
        base = base_delay or self.config.base_delay
        delay = base * (self.config.exponential_base ** attempt)
        # Add jitter to prevent thundering herd
        jitter = delay * 0.1 * (time.time() % 1)  # 0-10% jitter
        return min(delay + jitter, self.config.max_delay)
    
    def request(self, method: str, url: str, **kwargs) -> Optional[requests.Response]:
        """
        Make rate-limited HTTP request with retries.
        
        Args:
            method: HTTP method
            url: Request URL  
            **kwargs: Additional arguments for requests
            
        Returns:
            Response object or None if failed
        """
        if not self.circuit_breaker.can_execute():
            print("WARNING:", f"{self.name}: Request blocked by circuit breaker")
            return None
        
        for attempt in range(self.config.max_retries + 1):
            try:
                # Wait for rate limit capacity
                self._wait_for_capacity()
                
                # Make the request
                response = self.session.request(method, url, **kwargs)
                
                # Handle different response codes
                if response.status_code == 429:  # Rate limited
                    retry_after = self._extract_retry_after(response)
                    if retry_after > 0:
                        wait_time = min(retry_after, self.config.max_delay)
                        print("WARNING:", f"{self.name}: Rate limited, waiting {wait_time:.2f}s (Retry-After)")
                        time.sleep(wait_time)
                    else:
                        backoff_delay = self._calculate_backoff_delay(attempt)
                        print("WARNING:", f"{self.name}: Rate limited, backoff {backoff_delay:.2f}s")
                        time.sleep(backoff_delay)
                    
                    if attempt < self.config.max_retries:
                        continue
                    else:
                        self.stats.rate_limited()
                        self.circuit_breaker.record_failure()
                        return None
                
                elif response.status_code >= 500:  # Server error
                    if attempt < self.config.max_retries:
                        backoff_delay = self._calculate_backoff_delay(attempt)
                        print("WARNING:", f"{self.name}: Server error {response.status_code}, retrying in {backoff_delay:.2f}s")
                        time.sleep(backoff_delay)
                        continue
                    else:
                        self.stats.failure()
                        self.circuit_breaker.record_failure()
                        return response
                
                elif 400 <= response.status_code < 500:  # Client error (don't retry)
                    if response.status_code != 404:  # 404 might be expected
                        self.stats.failure()
                        self.circuit_breaker.record_failure()
                    return response
                
                else:  # Success (2xx, 3xx)
                    self.stats.success()
                    self.circuit_breaker.record_success()
                    return response
                    
            except requests.exceptions.RequestException as e:
                if attempt < self.config.max_retries:
                    backoff_delay = self._calculate_backoff_delay(attempt)
                    print("WARNING:", f"{self.name}: Request failed ({e}), retrying in {backoff_delay:.2f}s")
                    time.sleep(backoff_delay)
                    continue
                else:
                    print("ERROR:", f"{self.name}: Request failed after {self.config.max_retries} retries: {e}")
                    self.stats.failure()
                    self.circuit_breaker.record_failure()
                    return None
            
            except Exception as e:
                print("ERROR:", f"{self.name}: Unexpected error: {e}")
                self.stats.failure()
                self.circuit_breaker.record_failure()
                return None
        
        return None
    
    def get(self, url: str, **kwargs) -> Optional[requests.Response]:
        """Make GET request."""
        return self.request('GET', url, **kwargs)
    
    def post(self, url: str, **kwargs) -> Optional[requests.Response]:
        """Make POST request."""
        return self.request('POST', url, **kwargs)
    
    def patch(self, url: str, **kwargs) -> Optional[requests.Response]:
        """Make PATCH request."""
        return self.request('PATCH', url, **kwargs)
    
    def delete(self, url: str, **kwargs) -> Optional[requests.Response]:
        """Make DELETE request."""
        return self.request('DELETE', url, **kwargs)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get client statistics."""
        return {
            'name': self.name,
            'total_requests': self.stats.total_requests,
            'successful_requests': self.stats.successful_requests,
            'failed_requests': self.stats.failed_requests,
            'rate_limited_requests': self.stats.rate_limited_requests,
            'success_rate': (self.stats.successful_requests / max(1, self.stats.total_requests)) * 100,
            'consecutive_failures': self.stats.consecutive_failures,
            'circuit_breaker_state': self.circuit_breaker.state.value,
            'last_request_time': self.stats.last_request_time,
            'last_success_time': self.stats.last_success_time
        }

class RequestQueue:
    """Queue for managing webhook-triggered requests."""
    
    def __init__(self, max_size: int = 1000, max_workers: int = 5):
        """
        Initialize request queue.
        
        Args:
            max_size: Maximum queue size
            max_workers: Maximum concurrent workers
        """
        self.queue = asyncio.Queue(maxsize=max_size)
        self.max_workers = max_workers
        self.workers = []
        self.running = False
        
    async def start(self):
        """Start queue workers."""
        if self.running:
            return
        
        self.running = True
        self.workers = [
            asyncio.create_task(self._worker(i))
            for i in range(self.max_workers)
        ]
        print(f"Started request queue with {self.max_workers} workers")
    
    async def stop(self):
        """Stop queue workers."""
        self.running = False
        
        # Cancel all workers
        for worker in self.workers:
            worker.cancel()
        
        # Wait for workers to finish
        await asyncio.gather(*self.workers, return_exceptions=True)
        self.workers = []
        print("Stopped request queue workers")
    
    async def enqueue(self, func: Callable, *args, **kwargs) -> bool:
        """
        Enqueue a function to be executed.
        
        Args:
            func: Function to execute
            *args: Function arguments
            **kwargs: Function keyword arguments
            
        Returns:
            True if enqueued, False if queue is full
        """
        try:
            await self.queue.put((func, args, kwargs))
            return True
        except asyncio.QueueFull:
            print("WARNING:", "Request queue is full, dropping request")
            return False
    
    async def _worker(self, worker_id: int):
        """Worker coroutine."""
        print(f"Request queue worker {worker_id} started")
        
        while self.running:
            try:
                # Get item from queue with timeout
                func, args, kwargs = await asyncio.wait_for(
                    self.queue.get(), timeout=1.0
                )
                
                # Execute function
                try:
                    if asyncio.iscoroutinefunction(func):
                        await func(*args, **kwargs)
                    else:
                        # Run in thread pool for blocking functions
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(None, lambda: func(*args, **kwargs))
                except Exception as e:
                    print("ERROR:", f"Worker {worker_id} error executing task: {e}")
                
                # Mark task as done
                self.queue.task_done()
                
            except asyncio.TimeoutError:
                # No item in queue, continue
                continue
            except asyncio.CancelledError:
                break
            except Exception as e:
                print("ERROR:", f"Worker {worker_id} unexpected error: {e}")
        
        print(f"Request queue worker {worker_id} stopped")

def rate_limited(config: Optional[RateLimitConfig] = None):
    """
    Decorator for rate limiting functions.
    
    Args:
        config: Rate limit configuration
        
    Returns:
        Decorated function
    """
    def decorator(func):
        client = RateLimitedClient(name=func.__name__, config=config)
        
        @wraps(func)
        def wrapper(*args, **kwargs):
            # This is a simple decorator - for HTTP requests use RateLimitedClient directly
            if not client.circuit_breaker.can_execute():
                print("WARNING:", f"Function {func.__name__} blocked by circuit breaker")
                return None
            
            try:
                result = func(*args, **kwargs)
                client.circuit_breaker.record_success()
                return result
            except Exception as e:
                client.circuit_breaker.record_failure()
                raise
        
        wrapper.get_stats = client.get_stats
        return wrapper
    
    return decorator

# Global rate limited clients for different services
graph_client = RateLimitedClient(
    name="microsoft_graph",
    config=RateLimitConfig(
        requests_per_second=10.0,
        requests_per_minute=600.0,
        max_retries=3,
        base_delay=1.0
    )
)

mistral_client = RateLimitedClient(
    name="mistral_ocr", 
    config=RateLimitConfig(
        requests_per_second=2.0,   # More conservative for OCR
        requests_per_minute=60.0,
        max_retries=5,
        base_delay=2.0
    )
)

supabase_client = RateLimitedClient(
    name="supabase",
    config=RateLimitConfig(
        requests_per_second=20.0,  # Supabase is generally more tolerant
        requests_per_minute=1000.0,
        max_retries=3,
        base_delay=0.5
    )
)