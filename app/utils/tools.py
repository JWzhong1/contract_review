
# You should define or import active_connections before using it.
# For example, if it's a global dictionary, define it here:
active_connections = {}

def notify_review_complete(task_id: str):
    websocket = active_connections.get(task_id)
    if websocket:
        import asyncio
        asyncio.create_task(websocket.send_json({"event": "review_complete", "task_id": task_id}))