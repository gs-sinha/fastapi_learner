# Fire-and-Forget vs Wait-for-Result Batching

This document explains the two batching patterns available in the smart batch processor and when to use each.

## Two Batching Patterns

### 1. **Wait-for-Result Batching** (Default)
```python
# Waits for the batch to complete and returns actual result
result = await queue_user_creation(user_data, wait_for_result=True)
# Returns: {"id": 123, "email": "user@example.com", "status": "created"}
```

### 2. **Fire-and-Forget Batching** 
```python
# Returns immediately with queue confirmation
result = await queue_user_creation(user_data, wait_for_result=False)
# Returns: {"item_id": "abc123", "status": "queued", "message": "Item queued for batch processing"}
```

## Performance Comparison

| Pattern | Response Time | Throughput | Use Case |
|---------|--------------|------------|----------|
| **Wait-for-Result** | 100-2000ms | Moderate | When you need confirmation |
| **Fire-and-Forget** | 1-10ms | Very High | When you need speed |

## When to Use Each Pattern

### **Wait-for-Result** ✅
- **User Registration**: Need to confirm user was created
- **Order Creation**: Need order ID for confirmation page
- **Payment Processing**: Need transaction confirmation
- **Critical Operations**: Where you need immediate feedback

### **Fire-and-Forget** 🚀
- **Analytics Tracking**: Page views, clicks, events
- **Audit Logging**: User actions, system events
- **Notifications**: Welcome emails, push notifications
- **Metrics Collection**: Performance data, usage stats
- **Background Updates**: View counts, popularity scores

## API Examples

### **Wait-for-Result Endpoints**

```bash
# Create user - waits for completion
curl -X POST "http://localhost:8000/smart-batch/users/create" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "username": "user123", "password": "password123"}'

# Response (after 100-2000ms):
{
  "message": "User created successfully",
  "user": {
    "id": 123,
    "email": "user@example.com", 
    "username": "user123",
    "status": "created"
  }
}
```

### **Fire-and-Forget Endpoints**

```bash
# Create user - returns immediately
curl -X POST "http://localhost:8000/smart-batch/users/create-fast" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "username": "user123", "password": "password123"}'

# Response (after 1-10ms):
{
  "message": "User creation queued successfully",
  "queue_info": {
    "item_id": "abc123",
    "status": "queued",
    "queued_at": "2023-01-01T10:00:00Z"
  },
  "note": "User will be created in background via batching"
}
```

### **Flexible Endpoints**

```bash
# Product view tracking - choose your pattern
curl -X POST "http://localhost:8000/smart-batch/products/1/view?wait_for_result=false" \
  -H "Authorization: Bearer <token>"

# Fire-and-forget response (1-5ms):
{
  "message": "View tracked (fire-and-forget)",
  "product_id": 1,
  "queue_info": {"item_id": "xyz789", "status": "queued"},
  "wait_for_result": false
}
```

## Performance Demonstrations

### **High-Throughput Fire-and-Forget Test**

```bash
# Test 1000 concurrent fire-and-forget requests
curl -X POST "http://localhost:8000/smart-batch/demo/fire-and-forget-load-test?num_requests=1000" \
  -H "Authorization: Bearer <token>"

# Typical results:
{
  "message": "Queued 1000 requests using fire-and-forget batching",
  "total_time": 0.5,
  "avg_response_time": 0.0005,
  "requests_per_second": 2000,
  "note": "Users will be created in background via batching"
}
```

### **Analytics Event Tracking**

```bash
# Fire-and-forget analytics (perfect for high-volume tracking)
curl -X POST "http://localhost:8000/smart-batch/analytics/event" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "page_view",
    "event_data": {
      "page": "/products/123",
      "user_agent": "Mozilla/5.0...",
      "referrer": "https://google.com"
    }
  }'

# Response (1-3ms):
{
  "message": "Analytics event queued",
  "event_type": "page_view",
  "queue_info": {"item_id": "event_456", "status": "queued"}
}
```

## Real-World Usage Patterns

### **E-commerce Product Page**

```python
# Product page view handler
@router.get("/products/{product_id}")
async def view_product(product_id: int, current_user = Depends(get_optional_user)):
    # Get product data (immediate)
    product = await ProductService.get_product_by_id(db, product_id)
    
    # Track view (fire-and-forget - don't slow down page load)
    await queue_product_view(product_id, current_user.id, wait_for_result=False)
    
    # Track analytics (fire-and-forget)
    await queue_audit_log(
        action="product_page_view",
        user_id=current_user.id or 0,
        details={"product_id": product_id},
        wait_for_result=False
    )
    
    return product  # Fast response, tracking happens in background
```

### **User Registration Flow**

```python
# Registration endpoint
@router.post("/register")
async def register_user(user_data: UserCreate):
    # Create user (wait for result - need user ID for response)
    user = await queue_user_creation(user_data, wait_for_result=True)
    
    # Send welcome email (fire-and-forget)
    await queue_notification(
        "email", 
        user["email"], 
        "Welcome to our platform!",
        wait_for_result=False
    )
    
    # Track registration analytics (fire-and-forget)
    await queue_audit_log(
        action="user_registered",
        user_id=user["id"],
        details={"signup_method": "web"},
        wait_for_result=False
    )
    
    return {"user": user, "message": "Registration successful"}
```

### **High-Volume API Endpoint**

```python
# API endpoint that needs to handle 10,000+ requests/minute
@router.post("/api/events")
async def track_event(event_data: Dict[str, Any]):
    # Fire-and-forget for maximum throughput
    result = await queue_audit_log(
        action="api_event",
        user_id=event_data.get("user_id", 0),
        details=event_data,
        wait_for_result=False
    )
    
    return {"status": "queued", "item_id": result["item_id"]}
    # Response time: 1-5ms, can handle thousands of concurrent requests
```

## Monitoring and Debugging

### **Check Processing Status**

```bash
# Get batch processor statistics
curl "http://localhost:8000/smart-batch/stats" \
  -H "Authorization: Bearer <token>"

# Response shows both patterns:
{
  "batch_processors": {
    "user_creation": {
      "total_items_processed": 5000,
      "total_batches_processed": 100,
      "pending_items": 15,  # Items waiting to be batched
      "is_running": true
    }
  }
}
```

### **Queue Health Monitoring**

```python
# Monitor queue sizes and processing rates
def monitor_queue_health():
    stats = batch_manager.get_all_stats()
    
    for processor_name, stats in stats.items():
        pending_items = stats["pending_items"]
        
        if pending_items > 1000:  # Queue getting too large
            logger.warning(f"Queue {processor_name} has {pending_items} pending items")
            
        processing_rate = stats["total_items_processed"] / stats["total_processing_time"]
        logger.info(f"Processor {processor_name}: {processing_rate:.1f} items/second")
```

## Best Practices

### **Choose the Right Pattern**

1. **Fire-and-Forget For:**
   - Analytics and metrics
   - Audit logging
   - Notifications
   - Non-critical updates
   - High-volume operations

2. **Wait-for-Result For:**
   - User registration
   - Order creation
   - Payment processing
   - Operations needing confirmation

### **Error Handling**

```python
try:
    # Fire-and-forget operations can still fail at queue level
    result = await queue_audit_log(action, user_id, details, wait_for_result=False)
    
    # But they won't fail due to database issues (those happen in background)
    
except Exception as e:
    # This would be a queue/system error, not a database error
    logger.error(f"Failed to queue operation: {e}")
    # Handle gracefully - maybe log locally or skip
```

### **Performance Tuning**

```python
# Configure different strategies for different use cases
batch_manager.register_processor(
    name="high_volume_analytics",
    batch_processor=process_analytics_events,
    max_batch_size=1000,        # Large batches for efficiency
    max_wait_time=10.0,         # Can wait longer
    max_concurrent_batches=1    # Process sequentially
)

batch_manager.register_processor(
    name="critical_operations", 
    batch_processor=process_critical_ops,
    max_batch_size=50,          # Smaller batches for faster processing
    max_wait_time=1.0,          # Process quickly
    max_concurrent_batches=3    # Allow concurrent processing
)
```

This dual-pattern approach gives you the flexibility to optimize for either **speed** (fire-and-forget) or **reliability** (wait-for-result) depending on your specific use case!
