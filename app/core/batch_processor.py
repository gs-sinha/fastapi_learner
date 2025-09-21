"""
Smart batching system for database operations.

This system collects individual requests and processes them in batches
to reduce database load and improve performance.

Key concepts:
1. Request buffering - collect requests before processing
2. Time-based and size-based batching
3. Automatic batch processing
4. Async coordination between requests and batch processor
"""
import asyncio
from typing import List, Dict, Any, Callable, Optional, TypeVar, Generic
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import uuid
from enum import Enum

logger = logging.getLogger(__name__)

T = TypeVar('T')


class BatchStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class BatchItem:
    """Individual item to be processed in a batch."""
    id: str
    data: Any
    future: asyncio.Future
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def __post_init__(self):
        if not self.future:
            self.future = asyncio.Future()


@dataclass
class Batch:
    """A batch of items to be processed together."""
    id: str
    items: List[BatchItem] = field(default_factory=list)
    status: BatchStatus = BatchStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    processed_at: Optional[datetime] = None
    error: Optional[str] = None
    
    def add_item(self, item: BatchItem):
        """Add an item to the batch."""
        self.items.append(item)
    
    def mark_completed(self, results: List[Any]):
        """Mark batch as completed and set results for all items."""
        self.status = BatchStatus.COMPLETED
        self.processed_at = datetime.utcnow()
        
        for item, result in zip(self.items, results):
            if item.future and not item.future.done():
                item.future.set_result(result)
    
    def mark_failed(self, error: Exception):
        """Mark batch as failed and set exception for all items."""
        self.status = BatchStatus.FAILED
        self.processed_at = datetime.utcnow()
        self.error = str(error)
        
        for item in self.items:
            if item.future and not item.future.done():
                item.future.set_exception(error)


class SmartBatchProcessor(Generic[T]):
    """
    Smart batch processor that collects individual requests and processes them in batches.
    
    Features:
    - Time-based batching (max wait time)
    - Size-based batching (max batch size)
    - Automatic batch processing
    - Request-response coordination via futures
    """
    
    def __init__(
        self,
        batch_processor: Callable[[List[T]], List[Any]],
        max_batch_size: int = 100,
        max_wait_time: float = 2.0,  # seconds
        max_concurrent_batches: int = 3
    ):
        self.batch_processor = batch_processor
        self.max_batch_size = max_batch_size
        self.max_wait_time = max_wait_time
        self.max_concurrent_batches = max_concurrent_batches
        
        # Internal state
        self.pending_items: List[BatchItem] = []
        self.active_batches: Dict[str, Batch] = {}
        self.processing_semaphore = asyncio.Semaphore(max_concurrent_batches)
        self._processor_task: Optional[asyncio.Task] = None
        self._running = False
        self._lock = asyncio.Lock()
        
        # Metrics
        self.total_items_processed = 0
        self.total_batches_processed = 0
        self.total_processing_time = 0.0
    
    async def start(self):
        """Start the batch processor."""
        if self._running:
            return
        
        self._running = True
        self._processor_task = asyncio.create_task(self._batch_processor_loop())
        logger.info("Smart batch processor started")
    
    async def stop(self):
        """Stop the batch processor and process remaining items."""
        if not self._running:
            return
        
        self._running = False
        
        # Process any remaining items
        async with self._lock:
            if self.pending_items:
                await self._create_and_process_batch(self.pending_items.copy())
                self.pending_items.clear()
        
        # Cancel the processor task
        if self._processor_task:
            self._processor_task.cancel()
            try:
                await self._processor_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Smart batch processor stopped")
    
    async def add_item(self, data: T, wait_for_result: bool = True) -> Any:
        """
        Add an item to be processed in a batch.
        
        Args:
            data: The data to be processed
            wait_for_result: If True, waits for the batch to complete and returns result.
                           If False, returns immediately with just the item ID.
        
        Returns:
            If wait_for_result=True: The actual result once batch is processed
            If wait_for_result=False: Dict with item_id and status info
        """
        if not self._running:
            raise RuntimeError("Batch processor is not running")
        
        # Create batch item with future for result coordination
        item = BatchItem(
            id=str(uuid.uuid4()),
            data=data,
            future=asyncio.Future() if wait_for_result else None
        )
        
        # Add to pending items
        async with self._lock:
            self.pending_items.append(item)
            
            # Check if we should process immediately (batch size reached)
            if len(self.pending_items) >= self.max_batch_size:
                # Create batch and process it
                batch_items = self.pending_items.copy()
                self.pending_items.clear()
                
                # Process batch in background
                asyncio.create_task(self._create_and_process_batch(batch_items))
        
        # Return immediately if not waiting for result
        if not wait_for_result:
            return {
                "item_id": item.id,
                "status": "queued",
                "message": "Item queued for batch processing",
                "queued_at": item.created_at.isoformat()
            }
        
        # Wait for the result
        try:
            result = await item.future
            return result
        except Exception as e:
            logger.error(f"Error processing batch item {item.id}: {e}")
            raise
    
    async def _batch_processor_loop(self):
        """Main loop that processes batches based on time intervals."""
        while self._running:
            try:
                # Wait for the max wait time
                await asyncio.sleep(self.max_wait_time)
                
                # Check if there are pending items to process
                async with self._lock:
                    if self.pending_items:
                        # Check if oldest item has been waiting too long
                        oldest_item = min(self.pending_items, key=lambda x: x.created_at)
                        wait_time = (datetime.utcnow() - oldest_item.created_at).total_seconds()
                        
                        if wait_time >= self.max_wait_time:
                            # Process the batch
                            batch_items = self.pending_items.copy()
                            self.pending_items.clear()
                            
                            # Process batch in background
                            asyncio.create_task(self._create_and_process_batch(batch_items))
            
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in batch processor loop: {e}")
                await asyncio.sleep(1)  # Wait before retrying
    
    async def _create_and_process_batch(self, items: List[BatchItem]):
        """Create a batch and process it."""
        batch = Batch(
            id=str(uuid.uuid4()),
            items=items,
            status=BatchStatus.PENDING
        )
        
        self.active_batches[batch.id] = batch
        
        # Process the batch
        await self._process_batch(batch)
        
        # Clean up
        del self.active_batches[batch.id]
    
    async def _process_batch(self, batch: Batch):
        """Process a single batch."""
        async with self.processing_semaphore:  # Limit concurrent batches
            try:
                batch.status = BatchStatus.PROCESSING
                start_time = datetime.utcnow()
                
                logger.info(f"Processing batch {batch.id} with {len(batch.items)} items")
                
                # Extract data from batch items
                batch_data = [item.data for item in batch.items]
                
                # Call the batch processor function
                results = await self.batch_processor(batch_data)
                
                # Record metrics
                processing_time = (datetime.utcnow() - start_time).total_seconds()
                self.total_processing_time += processing_time
                self.total_items_processed += len(batch.items)
                self.total_batches_processed += 1
                
                # Mark batch as completed
                batch.mark_completed(results)
                
                logger.info(
                    f"Batch {batch.id} completed in {processing_time:.3f}s "
                    f"({len(batch.items)} items)"
                )
                
            except Exception as e:
                logger.error(f"Error processing batch {batch.id}: {e}")
                batch.mark_failed(e)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get processor statistics."""
        avg_processing_time = (
            self.total_processing_time / self.total_batches_processed
            if self.total_batches_processed > 0 else 0
        )
        
        return {
            "total_items_processed": self.total_items_processed,
            "total_batches_processed": self.total_batches_processed,
            "total_processing_time": self.total_processing_time,
            "avg_processing_time": avg_processing_time,
            "pending_items": len(self.pending_items),
            "active_batches": len(self.active_batches),
            "is_running": self._running
        }


class BatchProcessorManager:
    """
    Manager for multiple batch processors.
    
    Allows you to create different batch processors for different types of operations.
    """
    
    def __init__(self):
        self.processors: Dict[str, SmartBatchProcessor] = {}
    
    def register_processor(
        self,
        name: str,
        batch_processor: Callable,
        **kwargs
    ) -> SmartBatchProcessor:
        """Register a new batch processor."""
        processor = SmartBatchProcessor(batch_processor, **kwargs)
        self.processors[name] = processor
        return processor
    
    async def start_all(self):
        """Start all registered processors."""
        for name, processor in self.processors.items():
            await processor.start()
            logger.info(f"Started batch processor: {name}")
    
    async def stop_all(self):
        """Stop all registered processors."""
        for name, processor in self.processors.items():
            await processor.stop()
            logger.info(f"Stopped batch processor: {name}")
    
    def get_processor(self, name: str) -> Optional[SmartBatchProcessor]:
        """Get a processor by name."""
        return self.processors.get(name)
    
    async def add_item(self, processor_name: str, data: Any, wait_for_result: bool = True) -> Any:
        """Add an item to a specific processor."""
        processor = self.processors.get(processor_name)
        if not processor:
            raise ValueError(f"Processor {processor_name} not found")
        
        return await processor.add_item(data, wait_for_result=wait_for_result)
    
    def get_all_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all processors."""
        return {
            name: processor.get_stats()
            for name, processor in self.processors.items()
        }


# Global manager instance
batch_manager = BatchProcessorManager()
