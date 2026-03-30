import time
from openai import OpenAI
from app.config import settings

client = OpenAI(api_key=settings.openai_api_key)

_cached_vector_store_id = None


def ensure_vector_store():
    global _cached_vector_store_id

    if _cached_vector_store_id:
        return _cached_vector_store_id

    if settings.openai_vector_store_id:
        _cached_vector_store_id = settings.openai_vector_store_id
        return _cached_vector_store_id

    vs = client.vector_stores.create(
        name="Education Expert Public Demo"
    )
    _cached_vector_store_id = vs.id
    print("CREATED VECTOR STORE:", vs.id)
    return _cached_vector_store_id


def upload_file_to_openai(file_path: str):
    with open(file_path, "rb") as f:
        uploaded = client.files.create(
            file=f,
            purpose="assistants"
        )
    return uploaded.id


def add_file_to_vector_store(vector_store_id: str, file_id: str):
    return client.vector_stores.files.create(
        vector_store_id=vector_store_id,
        file_id=file_id
    )


def wait_until_file_ready(vector_store_id: str, vector_store_file_id: str):
    while True:
        result = client.vector_stores.files.retrieve(
            vector_store_id=vector_store_id,
            file_id=vector_store_file_id
        )

        if result.status == "completed":
            return

        if result.status in ["failed", "cancelled"]:
            raise RuntimeError(f"Vector store file failed with status: {result.status}")

        time.sleep(2)


def generate_answer(messages: list, vector_store_id: str) -> str:
    """
    Sử dụng OpenAI Assistants API để thực hiện File Search.
    """
    # 1. Tạo một Assistant tạm thời (hoặc bạn có thể tạo một lần duy nhất)
    assistant = client.beta.assistants.create(
        name="Education Assistant",
        instructions="You are an education expert. Answer questions based on the provided documents.",
        model="gpt-4o-mini",
        tools=[{"type": "file_search"}],
        tool_resources={"file_search": {"vector_store_ids": [vector_store_id]}}
    )

    # 2. Tạo Thread và thêm tin nhắn
    thread = client.beta.threads.create()
    
    for msg in messages:
        client.beta.threads.messages.create(
            thread_id=thread.id,
            role=msg["role"],
            content=msg["content"]
        )

    # 3. Chạy (Run) Assistant
    run = client.beta.threads.runs.create_and_poll(
        thread_id=thread.id,
        assistant_id=assistant.id
    )

    if run.status == 'completed':
        msgs = client.beta.threads.messages.list(thread_id=thread.id)
        # Lấy nội dung tin nhắn mới nhất từ Assistant
        for m in msgs:
            if m.role == "assistant":
                # Xóa assistant tạm sau khi dùng xong để tránh rác (optional)
                client.beta.assistants.delete(assistant.id)
                return m.content[0].text.value
    
    client.beta.assistants.delete(assistant.id)
    return "Xin lỗi, tôi không thể tìm thấy câu trả lời."


def delete_document_chunks(document_id: str):
    return