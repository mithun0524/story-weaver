import json
import requests
import os
import asyncio
from typing import Dict, Any, List, Optional, Callable
from google import genai

class WriterAgent:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv('GEMINI_API_KEY')
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY must be provided either as parameter or environment variable")
        os.environ['GOOGLE_API_KEY'] = self.api_key
        self.client = genai.Client(api_key=self.api_key)
        
    def generate_story_draft(self, outline_data: Dict[str, Any], model: str = "gemini-2.5-flash") -> Dict[str, Any]:
        """
        Takes outline and generates scene-by-scene story.
        Each scene as a separate text block.
        Save raw story to JSON.
        """
        
        story_data = {
            "title": outline_data.get("title", "Untitled Story"),
            "genre": outline_data.get("genre", "Unknown"),
            "theme": outline_data.get("theme", ""),
            "setting": outline_data.get("setting", ""),
            "main_character": outline_data.get("main_character", ""),
            "seed_input": outline_data.get("seed_input", ""),
            "agent": "writer_agent",
            "model_used": model,
            "chapters": []
        }
        
        # Generate story for each chapter
        for chapter in outline_data.get("chapters", []):
            chapter_story = self._generate_chapter_story(chapter, outline_data, model)
            story_data["chapters"].append(chapter_story)
        
        return story_data

    async def generate_story_draft_async(
        self,
        outline_data: Dict[str, Any],
        model: str = "gemini-2.5-flash",
        *,
        concurrency: int = 2,
        on_first_chapter: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """
        Async version that drafts chapters in parallel with a small concurrency cap.
        Calls on_first_chapter(chapter_story, partial_story_data) exactly once when chapter 1 is ready
        (or the first available chapter if 1 comes later).
        """

        story_data = {
            "title": outline_data.get("title", "Untitled Story"),
            "genre": outline_data.get("genre", "Unknown"),
            "theme": outline_data.get("theme", ""),
            "setting": outline_data.get("setting", ""),
            "main_character": outline_data.get("main_character", ""),
            "seed_input": outline_data.get("seed_input", ""),
            "agent": "writer_agent",
            "model_used": model,
            "chapters": []
        }

        chapters_outline: List[Dict[str, Any]] = outline_data.get("chapters", [])
        if not chapters_outline:
            return story_data

        sem = asyncio.Semaphore(max(1, concurrency))
        first_sent = False
        results: List[Dict[str, Any]] = []

        async def run_chapter(ch_outline: Dict[str, Any]):
            async with sem:
                # Run blocking generation in a thread to avoid blocking event loop
                return await asyncio.to_thread(self._generate_chapter_story, ch_outline, outline_data, model)

        # Prioritize chapter 1 if present by starting its task first
        tasks: List[asyncio.Task] = []
        chapter1 = next((c for c in chapters_outline if c.get("chapter_number") == 1), None)
        if chapter1:
            tasks.append(asyncio.create_task(run_chapter(chapter1)))
        for ch in chapters_outline:
            if chapter1 and ch is chapter1:
                continue
            tasks.append(asyncio.create_task(run_chapter(ch)))

        for coro in asyncio.as_completed(tasks):
            ch_story = await coro
            results.append(ch_story)

            # Send first chapter preview if not yet sent
            if not first_sent:
                # Prefer chapter 1; otherwise send the first available
                if ch_story.get("chapter_number") == 1 or len(results) == 1:
                    partial = dict(story_data)
                    partial["chapters"] = sorted(results, key=lambda c: c.get("chapter_number", 9999))
                    if on_first_chapter:
                        try:
                            on_first_chapter(ch_story, partial)
                        except Exception:
                            pass
                    first_sent = True

        # Final ordering by chapter number
        story_data["chapters"] = sorted(results, key=lambda c: c.get("chapter_number", 9999))
        return story_data
    
    def _generate_chapter_story(self, chapter_outline: Dict[str, Any], full_outline: Dict[str, Any], model: str) -> Dict[str, Any]:
        """Generate full story text for a single chapter"""
        
        prompt = f"""
        Write a detailed chapter for a story based on this outline:
        
        Story Title: {full_outline.get('title', 'Untitled')}
        Genre: {full_outline.get('genre', 'Adventure')}
        Setting: {full_outline.get('setting', 'Unknown')}
        Main Character: {full_outline.get('main_character', 'Protagonist')}
        
        Chapter {chapter_outline.get('chapter_number', 1)}: {chapter_outline.get('title', 'Untitled Chapter')}
        Chapter Summary: {chapter_outline.get('summary', 'No summary provided')}
        Key Scenes: {', '.join(chapter_outline.get('key_scenes', []))}
        
        Write this chapter as a complete narrative with:
        - Rich descriptions and dialogue
        - Clear scene transitions
        - Engaging storytelling
        - Approximately 500-1000 words
        
        Structure your response with clear scene breaks using "---SCENE---" as separators.
        """
        
        try:
            response = self.client.models.generate_content(
                model=model,
                contents=prompt
            )
            
            if response.text:
                generated_text = response.text
                
                # Split into scenes
                scenes = self._split_into_scenes(generated_text)
                
                return {
                    "chapter_number": chapter_outline.get("chapter_number", 1),
                    "title": chapter_outline.get("title", "Untitled Chapter"),
                    "summary": chapter_outline.get("summary", ""),
                    "illustration_prompt": chapter_outline.get("illustration_prompt", ""),
                    "scenes": scenes,
                    "full_text": generated_text,
                    "word_count": len(generated_text.split())
                }
            else:
                return self._create_fallback_chapter(chapter_outline)
                
        except Exception as e:
            print(f"Error generating chapter {chapter_outline.get('chapter_number', '?')}: {str(e)}")
            return self._create_fallback_chapter(chapter_outline)
    
    def _split_into_scenes(self, text: str) -> List[Dict[str, str]]:
        """Split chapter text into individual scenes"""
        scenes = []
        
        # Split by scene separator
        scene_texts = text.split("---SCENE---")
        
        for i, scene_text in enumerate(scene_texts):
            scene_text = scene_text.strip()
            if scene_text:
                scenes.append({
                    "scene_number": i + 1,
                    "text": scene_text,
                    "word_count": len(scene_text.split())
                })
        
        # If no scene separators found, treat entire text as one scene
        if not scenes and text.strip():
            scenes.append({
                "scene_number": 1,
                "text": text.strip(),
                "word_count": len(text.split())
            })
        
        return scenes
    
    def _create_fallback_chapter(self, chapter_outline: Dict[str, Any]) -> Dict[str, Any]:
        """Create fallback chapter if generation fails"""
        fallback_text = f"Chapter {chapter_outline.get('chapter_number', 1)}: {chapter_outline.get('title', 'Untitled')}\n\n"
        fallback_text += f"{chapter_outline.get('summary', 'This chapter could not be generated properly.')}\n\n"
        fallback_text += "The story continues with the planned events from the outline."
        
        return {
            "chapter_number": chapter_outline.get("chapter_number", 1),
            "title": chapter_outline.get("title", "Untitled Chapter"),
            "summary": chapter_outline.get("summary", ""),
            "illustration_prompt": chapter_outline.get("illustration_prompt", ""),
            "scenes": [{
                "scene_number": 1,
                "text": fallback_text,
                "word_count": len(fallback_text.split())
            }],
            "full_text": fallback_text,
            "word_count": len(fallback_text.split()),
            "error": "Fallback chapter generated due to API error"
        }
    
    def load_outline(self, outline_path: str) -> Dict[str, Any]:
        """Load outline from JSON file"""
        with open(outline_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def save_story_draft(self, story_data: Dict[str, Any], story_id: str) -> str:
        """Save story draft to JSON file"""
        stories_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "stories")
        os.makedirs(stories_dir, exist_ok=True)
        
        filename = f"{story_id}_draft.json"
        filepath = os.path.join(stories_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(story_data, f, indent=2, ensure_ascii=False)
        
        return filepath

    def save_partial_draft(self, story_data: Dict[str, Any], story_id: str) -> str:
        """Save a partial draft (chapters generated so far) to the same draft file."""
        return self.save_story_draft(story_data, story_id)
    
    def generate_from_outline_file(self, outline_path: str, story_id: str, model: str = "gemini-2.5-flash") -> str:
        """Complete workflow: load outline, generate story, save draft"""
        outline_data = self.load_outline(outline_path)
        story_data = self.generate_story_draft(outline_data, model)
        return self.save_story_draft(story_data, story_id)