from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
import uuid
import os
import json
import asyncio
from datetime import datetime
from time import perf_counter
from dotenv import load_dotenv
from fastapi.responses import StreamingResponse, PlainTextResponse

# Load environment variables
load_dotenv()

# Import agents
from agents.outline_agent import OutlineAgent
from agents.writer_agent import WriterAgent
from agents.editor_agent import EditorAgent
from agents.illustration_agent import IllustrationAgent
from agents.assembler_agent import AssemblerAgent
from storage.story_saver import StorySaver

app = FastAPI(title="Story Weaver API", version="1.0.0")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize agents and storage with API keys
gemini_api_key = os.getenv('GEMINI_API_KEY')
stable_horde_api_key = os.getenv('STABLE_HORDE_API_KEY', '0000000000')
outline_agent = OutlineAgent(api_key=gemini_api_key)
writer_agent = WriterAgent(api_key=gemini_api_key)
editor_agent = EditorAgent(api_key=gemini_api_key)
illustration_agent = IllustrationAgent(api_key=stable_horde_api_key)
assembler_agent = AssemblerAgent()
story_saver = StorySaver()
USE_ASYNC_PIPELINE = os.getenv('USE_ASYNC_PIPELINE', 'true').lower() == 'true'
WRITER_CONCURRENCY = int(os.getenv('WRITER_CONCURRENCY', '2'))

# Request/Response models
class StoryRequest(BaseModel):
    seed_input: str
    writing_style: Optional[str] = "whimsical"
    model: Optional[str] = "gemini-2.5-flash"
    editor_model: Optional[str] = "gemini-2.5-flash"
    stable_horde_api_key: Optional[str] = None
    generate_illustrations: Optional[bool] = True
    generate_html: Optional[bool] = True

class StoryResponse(BaseModel):
    story_id: str
    status: str
    message: str
    files_created: Optional[Dict[str, str]] = None

class StoryStatus(BaseModel):
    story_id: str
    status: str
    progress: Dict[str, Any]
    current_stage: str
    timings: Dict[str, Optional[float]] = Field(default_factory=dict)
    preview_available: bool = False
    preview_stage: Optional[str] = None
    preview_ready_at: Optional[str] = None
    preview_file: Optional[str] = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

# In-memory storage for tracking story generation status
story_status_cache = {}
model_ready = False
model_ready_message = "warming"

@app.get("/")
async def root():
    return {"message": "Story Weaver API is running"}

@app.get("/ready")
async def ready_check():
    status = {
        "ready": model_ready,
        "message": model_ready_message,
        "timestamp": datetime.now().isoformat()
    }
    return status

@app.post("/generate-story", response_model=StoryResponse)
async def generate_story(request: StoryRequest, background_tasks: BackgroundTasks):
    """
    Generate a complete story from seed input through all agents
    """
    story_id = str(uuid.uuid4())
    
    # Initialize status tracking
    story_status_cache[story_id] = {
        "status": "processing",
        "current_stage": "outline",
        "progress": {
            "outline_complete": False,
            "draft_complete": False,
            "editing_complete": False,
            "illustration_complete": False,
            "assembly_complete": False
        },
        "timings": {
            "outline": None,
            "draft": None,
            "editing": None,
            "illustration": None,
            "assembly": None
        },
        "error": None,
        "started_at": datetime.now().isoformat(),
        "preview_available": False,
        "preview_stage": None,
        "preview_ready_at": None,
        "preview_file": None
    }
    
    # Start background task for story generation
    background_tasks.add_task(
        process_story_pipeline, 
        story_id, 
        request.seed_input,
        request.writing_style,
        request.model,
        request.editor_model,
        request.stable_horde_api_key,
        request.generate_illustrations,
        request.generate_html
    )
    
    return StoryResponse(
        story_id=story_id,
        status="processing",
        message="Story generation started. Use /story-status/{story_id} to check progress."
    )

async def process_story_pipeline(
    story_id: str,
    seed_input: str,
    writing_style: str,
    model: str,
    editor_model: str,
    stable_horde_api_key: Optional[str],
    generate_illustrations: bool,
    generate_html: bool
):
    """Background task to process the complete story generation pipeline"""
    
    try:
        # Stage 1: Generate Outline
        story_status_cache[story_id]["current_stage"] = "outline"
        outline_stage_start = perf_counter()
        outline_data = outline_agent.generate_outline(seed_input, model)
        outline_path = await asyncio.to_thread(outline_agent.save_outline, outline_data, story_id)
        story_status_cache[story_id]["progress"]["outline_complete"] = True
        story_status_cache[story_id]["timings"]["outline"] = round(perf_counter() - outline_stage_start, 3)
        
        # Stage 2: Generate Draft (async parallel chapters)
        story_status_cache[story_id]["current_stage"] = "draft"
        draft_stage_start = perf_counter()

        def on_first_chapter(chapter_story, partial_story):
            draft_path_local = writer_agent.save_partial_draft(partial_story, story_id)
            story_status_cache[story_id]["preview_available"] = True
            story_status_cache[story_id]["preview_stage"] = "draft"
            story_status_cache[story_id]["preview_ready_at"] = datetime.now().isoformat()
            story_status_cache[story_id]["preview_file"] = draft_path_local

        if USE_ASYNC_PIPELINE:
            draft_data = await writer_agent.generate_story_draft_async(
                outline_data,
                model,
                concurrency=max(1, WRITER_CONCURRENCY),
                on_first_chapter=on_first_chapter
            )
        else:
            draft_data = writer_agent.generate_story_draft(outline_data, model)

        draft_path = await asyncio.to_thread(writer_agent.save_story_draft, draft_data, story_id)
        story_status_cache[story_id]["progress"]["draft_complete"] = True
        story_status_cache[story_id]["timings"]["draft"] = round(perf_counter() - draft_stage_start, 3)
        # Ensure preview points to the full draft once done
        story_status_cache[story_id]["preview_file"] = draft_path
        
        # Stage 3: Edit Story
        story_status_cache[story_id]["current_stage"] = "editing"
        editing_stage_start = perf_counter()
        edited_data = editor_agent.edit_story(draft_data, writing_style, editor_model)
        edited_path = await asyncio.to_thread(editor_agent.save_edited_story, edited_data, story_id)
        story_status_cache[story_id]["progress"]["editing_complete"] = True
        story_status_cache[story_id]["preview_stage"] = "edited"
        story_status_cache[story_id]["preview_file"] = edited_path
        story_status_cache[story_id]["timings"]["editing"] = round(perf_counter() - editing_stage_start, 3)
        
        # Stage 4: Generate Illustrations (if requested)
        if generate_illustrations:
            story_status_cache[story_id]["current_stage"] = "illustration"
            illustration_stage_start = perf_counter()
            if stable_horde_api_key:
                illustration_agent.api_key = stable_horde_api_key
            illustrated_data = illustration_agent.generate_illustrations(edited_data, story_id)
            illustrated_path = await asyncio.to_thread(illustration_agent.save_illustrated_story, illustrated_data, story_id)
            story_status_cache[story_id]["preview_stage"] = "illustrated"
            story_status_cache[story_id]["preview_file"] = illustrated_path
        else:
            # Skip illustrations, use edited data for assembly
            illustrated_data = edited_data
            illustrated_path = edited_path
        
        story_status_cache[story_id]["progress"]["illustration_complete"] = True
        if generate_illustrations:
            story_status_cache[story_id]["timings"]["illustration"] = round(perf_counter() - illustration_stage_start, 3)
        
        # Stage 5: Assemble Final Story
        story_status_cache[story_id]["current_stage"] = "assembly"
        assembly_stage_start = perf_counter()
        final_result = assembler_agent.assemble_from_illustrated_file(
            illustrated_path, story_id, generate_html
        )
        story_status_cache[story_id]["progress"]["assembly_complete"] = True
        story_status_cache[story_id]["preview_stage"] = "final"
        story_status_cache[story_id]["preview_file"] = final_result.get("json_path")
        story_status_cache[story_id]["timings"]["assembly"] = round(perf_counter() - assembly_stage_start, 3)
        
        # Mark as completed
        story_status_cache[story_id]["status"] = "completed"
        story_status_cache[story_id]["current_stage"] = "completed"
        story_status_cache[story_id]["files_created"] = final_result
        story_status_cache[story_id]["completed_at"] = datetime.now().isoformat()
        
    except Exception as e:
        story_status_cache[story_id]["status"] = "error"
        story_status_cache[story_id]["error"] = str(e)
        story_status_cache[story_id]["failed_at"] = datetime.now().isoformat()


async def sse_event(payload: Dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


@app.get("/story-stream/{story_id}")
async def stream_story(request: Request, story_id: str):
    """Stream status/preview updates via Server-Sent Events."""
    if story_id not in story_status_cache:
        raise HTTPException(status_code=404, detail="Story not found")

    async def event_generator():
        last_snapshot: Optional[str] = None
        try:
            while True:
                if await request.is_disconnected():
                    break

                status_data = story_status_cache.get(story_id)
                if not status_data:
                    break

                snapshot = json.dumps({
                    "status": status_data.get("status"),
                    "current_stage": status_data.get("current_stage"),
                    "progress": status_data.get("progress"),
                    "timings": status_data.get("timings"),
                    "preview_available": status_data.get("preview_available"),
                    "preview_stage": status_data.get("preview_stage"),
                    "preview_ready_at": status_data.get("preview_ready_at"),
                    "started_at": status_data.get("started_at"),
                    "completed_at": status_data.get("completed_at")
                }, sort_keys=True)

                if snapshot != last_snapshot:
                    last_snapshot = snapshot
                    payload = {
                        "type": "status",
                        "story_id": story_id,
                        "data": json.loads(snapshot),
                        "ts": datetime.now().isoformat()
                    }
                    yield await sse_event(payload)

                    # If preview available, emit a hint (client may fetch /story-preview)
                    if status_data.get("preview_available"):
                        yield await sse_event({
                            "type": "preview",
                            "story_id": story_id,
                            "stage": status_data.get("preview_stage"),
                            "ts": datetime.now().isoformat()
                        })

                # heartbeat every ~1.5s
                await asyncio.sleep(1.5)
        except asyncio.CancelledError:
            return

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/story-status/{story_id}", response_model=StoryStatus)
async def get_story_status(story_id: str):
    """Get the current status of story generation"""
    
    if story_id not in story_status_cache:
        raise HTTPException(status_code=404, detail="Story not found")
    
    status_data = story_status_cache[story_id]
    
    return StoryStatus(
        story_id=story_id,
        status=status_data["status"],
        progress=status_data["progress"],
        current_stage=status_data["current_stage"],
        timings=status_data.get("timings", {}),
        preview_available=status_data.get("preview_available", False),
        preview_stage=status_data.get("preview_stage"),
        preview_ready_at=status_data.get("preview_ready_at"),
        preview_file=status_data.get("preview_file"),
        error=status_data.get("error"),
        started_at=status_data.get("started_at"),
        completed_at=status_data.get("completed_at")
    )


@app.get("/story-preview/{story_id}")
async def get_story_preview(story_id: str):
    """Return the first available chapter while the rest of the pipeline continues."""

    if story_id not in story_status_cache:
        raise HTTPException(status_code=404, detail="Story not found")

    status_data = story_status_cache[story_id]

    if not status_data.get("preview_available"):
        raise HTTPException(status_code=404, detail="Preview not available yet")

    preview_file = status_data.get("preview_file")
    if not preview_file:
        raise HTTPException(status_code=404, detail="Preview file not ready")

    file_path = preview_file
    if not os.path.exists(file_path):
        candidate = os.path.join(story_saver.stories_dir, os.path.basename(preview_file))
        if os.path.exists(candidate):
            file_path = candidate
        else:
            raise HTTPException(status_code=404, detail="Preview file missing")

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            story_data = json.load(f)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to load preview") from exc

    chapters = story_data.get("chapters") or []
    first_chapter = chapters[0] if chapters else None

    chapter_payload = None
    if first_chapter:
        chapter_payload = {
            "chapter_number": first_chapter.get("chapter_number"),
            "title": first_chapter.get("title"),
            "summary": first_chapter.get("summary"),
            "scenes": [
                {
                    "scene_number": scene.get("scene_number"),
                    "text": scene.get("text", "")
                }
                for scene in first_chapter.get("scenes", [])
            ]
        }

    return {
        "story_id": story_id,
        "preview_stage": status_data.get("preview_stage"),
        "preview_ready_at": status_data.get("preview_ready_at"),
        "source": os.path.basename(file_path),
        "chapter": chapter_payload
    }

@app.post("/generate-outline")
async def generate_outline_only(seed_input: str, model: str = "gemini-2.5-flash"):
    """Generate only an outline from seed input"""
    
    story_id = str(uuid.uuid4())
    
    try:
        outline_data = outline_agent.generate_outline(seed_input, model)
        outline_path = outline_agent.save_outline(outline_data, story_id)
        
        return {
            "story_id": story_id,
            "status": "completed",
            "outline_path": outline_path,
            "outline_data": outline_data
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate-draft/{story_id}")
async def generate_draft_from_outline(story_id: str, model: str = "gemini-2.5-flash"):
    """Generate draft from existing outline"""
    
    try:
        outline_path = os.path.join(story_saver.stories_dir, f"{story_id}_outline.json")
        if not os.path.exists(outline_path):
            raise HTTPException(status_code=404, detail="Outline not found for this story")
        
        draft_path = writer_agent.generate_from_outline_file(outline_path, story_id, model)
        
        return {
            "story_id": story_id,
            "status": "completed", 
            "draft_path": draft_path
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/stories")
async def list_all_stories():
    """List all stories in the system"""
    
    try:
        summary = story_saver.get_all_stories_summary()
        return summary
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/active-stories")
async def list_active_stories():
    """List active (in-memory) stories, including those not yet persisted to disk."""
    try:
        active = []
        for story_id, status_data in story_status_cache.items():
            # Derive completion percentage from any persisted files (may be 0 early on)
            try:
                progress = story_saver.get_story_progress(story_id)
                completion = progress.get("completion_percentage", 0)
            except Exception:
                completion = 0

            active.append({
                "story_id": story_id,
                # Minimal fields expected by frontend list; filled with placeholders until persisted files exist
                "title": "Untitled Story",
                "genre": "Unknown",
                "seed_input": "",
                "writing_style": "",
                "creation_date": status_data.get("started_at"),
                "completion_percentage": completion,
                "status": status_data.get("status", "processing"),
                "current_stage": status_data.get("current_stage", "outline"),
            })

        return {"total_active": len(active), "stories": active}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/story/{story_id}")
async def get_story_details(story_id: str):
    """Get detailed information about a specific story"""
    
    try:
        progress = story_saver.get_story_progress(story_id)
        
        if not any(progress[stage] for stage in ["outline_complete", "draft_complete", "editing_complete", "illustration_complete", "assembly_complete"]):
            raise HTTPException(status_code=404, detail="Story not found")
        
        # Try to load the most complete version
        story_data = None
        for file_type in ["final", "illustrated", "edited", "drafts", "outlines"]:
            files = progress["files"][file_type]
            if files:
                try:
                    story_data = story_saver.load_json(files[0])
                    break
                except:
                    continue
        
        return {
            "story_id": story_id,
            "progress": progress,
            "story_data": story_data
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/story/{story_id}")
async def delete_story(story_id: str, keep_final: bool = True):
    """Delete story files"""
    
    try:
        result = story_saver.cleanup_story_files(story_id, keep_final)
        
        # Also remove from status cache
        if story_id in story_status_cache:
            del story_status_cache[story_id]
        
        return {
            "story_id": story_id,
            "status": "deleted",
            "deleted_files": result["deleted_files"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "agents": {
            "outline_agent": "ready",
            "writer_agent": "ready", 
            "editor_agent": "ready",
            "illustration_agent": "ready",
            "assembler_agent": "ready"
        }
    }


@app.on_event("startup")
async def on_startup():
    global model_ready, model_ready_message
    model_ready = False
    if not gemini_api_key:
        model_ready_message = "missing GEMINI_API_KEY"
        return

    model_ready_message = "warming"

    async def perform_prewarm():
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, outline_agent.warmup)

    try:
        warmed = await asyncio.wait_for(perform_prewarm(), timeout=25)
        if warmed:
            model_ready = True
            model_ready_message = "ready"
        else:
            model_ready = False
            model_ready_message = "warmup_failed"
    except Exception as exc:
        model_ready = False
        model_ready_message = f"warmup_exception: {exc.__class__.__name__}"

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)