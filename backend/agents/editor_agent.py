import json
import requests
import os
from typing import Dict, Any, List
from google import genai

class EditorAgent:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv('GEMINI_API_KEY')
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY must be provided either as parameter or environment variable")
        os.environ['GOOGLE_API_KEY'] = self.api_key
        self.client = genai.Client(api_key=self.api_key)
        
    def edit_story(self, story_data: Dict[str, Any], writing_style: str = "whimsical", model: str = "gemini-2.0-flash") -> Dict[str, Any]:
        """
        Polishes grammar + style (choose: "dark fantasy", "whimsical", etc.)
        Uses Gemini 2.0 Flash for fast and high-quality editing.
        Saves cleaned version.
        """
        
        edited_story = {
            "title": story_data.get("title", "Untitled Story"),
            "genre": story_data.get("genre", "Unknown"),
            "theme": story_data.get("theme", ""),
            "setting": story_data.get("setting", ""),
            "main_character": story_data.get("main_character", ""),
            "seed_input": story_data.get("seed_input", ""),
            "writing_style": writing_style,
            "agent": "editor_agent",
            "model_used": model,
            "original_agent": story_data.get("agent", "unknown"),
            "chapters": []
        }
        
        # Edit each chapter
        for chapter in story_data.get("chapters", []):
            edited_chapter = self._edit_chapter(chapter, writing_style, model)
            edited_story["chapters"].append(edited_chapter)
        
        # Calculate total word count
        total_words = sum(ch.get("word_count", 0) for ch in edited_story["chapters"])
        edited_story["total_word_count"] = total_words
        
        return edited_story
    
    def _edit_chapter(self, chapter_data: Dict[str, Any], writing_style: str, model: str) -> Dict[str, Any]:
        """Edit a single chapter with the specified writing style"""
        
        original_text = chapter_data.get("full_text", "")
        
        style_prompts = {
            "whimsical": "Make this text whimsical and playful, with lighthearted language, creative descriptions, and a sense of wonder.",
            "dark fantasy": "Transform this into dark fantasy style with atmospheric descriptions, gothic elements, and mysterious undertones.",
            "sci-fi": "Adapt this to science fiction style with futuristic elements, technical details, and speculative concepts.",
            "romantic": "Enhance this with romantic elements, emotional depth, and passionate descriptions.",
            "thriller": "Make this suspenseful and thrilling with tension, fast pacing, and dramatic moments.",
            "literary": "Elevate this to literary fiction with sophisticated prose, deeper symbolism, and nuanced character development."
        }
        
        style_instruction = style_prompts.get(writing_style.lower(), style_prompts["whimsical"])
        
        prompt = f"""
        Edit this text. Fix grammar and apply {writing_style} style. Keep the same plot and actions.
        
        Text to edit:
        {original_text}
        
        Return only the corrected text:
        """
        
        try:
            response = self.client.models.generate_content(
                model=model,
                contents=prompt
            )
            
            if response.text:
                edited_text = response.text.strip()
                
                # Re-split into scenes if the original had scene structure
                edited_scenes = self._update_scenes_with_edited_text(
                    chapter_data.get("scenes", []), 
                    edited_text,
                    original_text
                )
                
                return {
                    "chapter_number": chapter_data.get("chapter_number", 1),
                    "title": chapter_data.get("title", "Untitled Chapter"),
                    "summary": chapter_data.get("summary", ""),
                    "illustration_prompt": chapter_data.get("illustration_prompt", ""),
                    "scenes": edited_scenes,
                    "full_text": edited_text,
                    "original_text": original_text,
                    "word_count": len(edited_text.split()),
                    "original_word_count": len(original_text.split()),
                    "writing_style": writing_style
                }
            else:
                return self._create_fallback_edit(chapter_data, writing_style)
                
        except Exception as e:
            print(f"Error editing chapter {chapter_data.get('chapter_number', '?')}: {str(e)}")
            return self._create_fallback_edit(chapter_data, writing_style)
    
    def _update_scenes_with_edited_text(self, original_scenes: List[Dict], edited_text: str, original_text: str) -> List[Dict]:
        """Update scene structure with edited text"""
        
        # If no original scenes, create one scene with all edited text
        if not original_scenes:
            return [{
                "scene_number": 1,
                "text": edited_text,
                "word_count": len(edited_text.split())
            }]
        
        # If original had multiple scenes, try to split edited text proportionally
        if len(original_scenes) > 1:
            # Simple approach: split edited text into same number of parts
            words = edited_text.split()
            words_per_scene = len(words) // len(original_scenes)
            
            updated_scenes = []
            start_idx = 0
            
            for i, original_scene in enumerate(original_scenes):
                if i == len(original_scenes) - 1:  # Last scene gets remaining words
                    scene_words = words[start_idx:]
                else:
                    scene_words = words[start_idx:start_idx + words_per_scene]
                
                scene_text = " ".join(scene_words)
                updated_scenes.append({
                    "scene_number": original_scene.get("scene_number", i + 1),
                    "text": scene_text,
                    "word_count": len(scene_words),
                    "original_word_count": original_scene.get("word_count", 0)
                })
                
                start_idx += words_per_scene
            
            return updated_scenes
        
        # Single scene case
        return [{
            "scene_number": 1,
            "text": edited_text,
            "word_count": len(edited_text.split()),
            "original_word_count": original_scenes[0].get("word_count", 0) if original_scenes else 0
        }]
    
    def _create_fallback_edit(self, chapter_data: Dict[str, Any], writing_style: str) -> Dict[str, Any]:
        """Create fallback edited chapter if API fails"""
        original_text = chapter_data.get("full_text", "")
        
        # Basic cleanup: fix common issues
        edited_text = self._basic_text_cleanup(original_text)
        
        return {
            "chapter_number": chapter_data.get("chapter_number", 1),
            "title": chapter_data.get("title", "Untitled Chapter"),
            "summary": chapter_data.get("summary", ""),
            "illustration_prompt": chapter_data.get("illustration_prompt", ""),
            "scenes": chapter_data.get("scenes", []),
            "full_text": edited_text,
            "original_text": original_text,
            "word_count": len(edited_text.split()),
            "original_word_count": len(original_text.split()),
            "writing_style": writing_style,
            "error": "Fallback editing applied due to API error"
        }
    
    def _basic_text_cleanup(self, text: str) -> str:
        """Basic text cleanup for fallback editing"""
        # Fix double spaces
        text = " ".join(text.split())
        
        # Fix basic punctuation spacing
        text = text.replace(" .", ".").replace(" ,", ",").replace(" !", "!").replace(" ?", "?")
        text = text.replace("( ", "(").replace(" )", ")")
        text = text.replace("\" ", "\"").replace(" \"", "\"")
        
        return text
    
    def load_story_draft(self, draft_path: str) -> Dict[str, Any]:
        """Load story draft from JSON file"""
        with open(draft_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def save_edited_story(self, edited_story: Dict[str, Any], story_id: str) -> str:
        """Save edited story to JSON file"""
        stories_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "stories")
        os.makedirs(stories_dir, exist_ok=True)
        
        filename = f"{story_id}_edited.json"
        filepath = os.path.join(stories_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(edited_story, f, indent=2, ensure_ascii=False)
        
        return filepath
    
    def edit_from_draft_file(self, draft_path: str, story_id: str, writing_style: str = "whimsical", model: str = "deepseek-r1:8b") -> str:
        """Complete workflow: load draft, edit story, save edited version"""
        draft_data = self.load_story_draft(draft_path)
        edited_data = self.edit_story(draft_data, writing_style, model)
        return self.save_edited_story(edited_data, story_id)