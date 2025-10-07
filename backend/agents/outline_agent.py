import json
import requests
import os
from typing import Dict, Any
from google import genai

class OutlineAgent:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv('GEMINI_API_KEY')
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY must be provided either as parameter or environment variable")
        os.environ['GOOGLE_API_KEY'] = self.api_key
        self.client = genai.Client(api_key=self.api_key)

    def warmup(self, model: str = "gemini-2.5-flash") -> bool:
        """Perform a lightweight request to ensure the model is ready."""
        try:
            # Minimal generation to trigger any lazy initialization without consuming many tokens
            self.client.models.generate_content(
                model=model,
                contents="Return the single word READY."  # short deterministic prompt
            )
            return True
        except Exception as exc:
            print(f"OutlineAgent warmup failed: {exc}")
            return False
        
    def generate_outline(self, seed_input: str, model: str = "gemini-2.5-flash") -> Dict[str, Any]:
        """
        Accepts seed input and uses Ollama (phi3 or mistral) to generate chapter outline.
        Stores outline as JSON.
        """
        
        prompt = f"""
        Create a detailed story outline based on this seed idea: "{seed_input}"
        
        Please structure your response as a JSON object with the following format:
        {{
            "title": "Story Title",
            "genre": "Genre of the story",
            "theme": "Main theme or message",
            "setting": "Where and when the story takes place",
            "main_character": "Brief description of protagonist",
            "chapters": [
                {{
                    "chapter_number": 1,
                    "title": "Chapter Title",
                    "summary": "What happens in this chapter",
                    "key_scenes": ["Scene 1 description", "Scene 2 description"],
                    "illustration_prompt": "Description for potential illustration"
                }}
            ]
        }}
        
        Create 3-5 chapters for a complete story arc. Make each chapter substantial with clear progression.
        """
        
        try:
            # Use Gemini API
            response = self.client.models.generate_content(
                model=model,
                contents=prompt
            )
            
            if response.text:
                generated_text = response.text
                
                # Try to extract JSON from the response
                outline_data = self._extract_json_from_response(generated_text)
                
                if outline_data:
                    # Add metadata
                    outline_data["seed_input"] = seed_input
                    outline_data["model_used"] = model
                    outline_data["agent"] = "outline_agent"
                    
                    return outline_data
                else:
                    # Fallback: create structured outline from raw text
                    return self._create_fallback_outline(seed_input, generated_text, model)
            else:
                raise Exception("No response from Gemini API")
                
        except Exception as e:
            print(f"Error generating outline: {str(e)}")
            return self._create_emergency_outline(seed_input, model)
    
    def _extract_json_from_response(self, text: str) -> Dict[str, Any]:
        """Extract JSON from Ollama response text"""
        try:
            # Try to find JSON in the response
            start_idx = text.find('{')
            end_idx = text.rfind('}') + 1
            
            if start_idx != -1 and end_idx != 0:
                json_str = text[start_idx:end_idx]
                return json.loads(json_str)
        except:
            pass
        
        return None
    
    def _create_fallback_outline(self, seed_input: str, raw_text: str, model: str) -> Dict[str, Any]:
        """Create a structured outline if JSON extraction fails"""
        return {
            "title": f"Story based on: {seed_input[:50]}...",
            "genre": "Adventure",
            "theme": "Journey and discovery",
            "setting": "To be determined",
            "main_character": "Protagonist from seed idea",
            "seed_input": seed_input,
            "model_used": model,
            "agent": "outline_agent",
            "raw_outline": raw_text,
            "chapters": [
                {
                    "chapter_number": 1,
                    "title": "Beginning",
                    "summary": "Introduction and setup",
                    "key_scenes": ["Opening scene", "Character introduction"],
                    "illustration_prompt": f"Scene showing {seed_input}"
                },
                {
                    "chapter_number": 2,
                    "title": "Development",
                    "summary": "Main conflict develops",
                    "key_scenes": ["Conflict emerges", "Character faces challenges"],
                    "illustration_prompt": "Dramatic scene showing conflict"
                },
                {
                    "chapter_number": 3,
                    "title": "Resolution",
                    "summary": "Story concludes",
                    "key_scenes": ["Climax", "Resolution"],
                    "illustration_prompt": "Final scene showing resolution"
                }
            ]
        }
    
    def _create_emergency_outline(self, seed_input: str, model: str) -> Dict[str, Any]:
        """Emergency fallback outline if all else fails"""
        return {
            "title": f"Emergency Story: {seed_input[:30]}",
            "genre": "Unknown",
            "theme": "Adventure",
            "setting": "Unknown setting",
            "main_character": "Unknown character",
            "seed_input": seed_input,
            "model_used": model,
            "agent": "outline_agent",
            "error": "Failed to generate proper outline",
            "chapters": [
                {
                    "chapter_number": 1,
                    "title": "Chapter 1",
                    "summary": f"Story begins with: {seed_input}",
                    "key_scenes": ["Opening"],
                    "illustration_prompt": seed_input
                }
            ]
        }
    
    def save_outline(self, outline_data: Dict[str, Any], story_id: str) -> str:
        """Save outline to JSON file"""
        stories_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "stories")
        os.makedirs(stories_dir, exist_ok=True)
        
        filename = f"{story_id}_outline.json"
        filepath = os.path.join(stories_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(outline_data, f, indent=2, ensure_ascii=False)
        
        return filepath