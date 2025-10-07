import json
import requests
import os
import time
import uuid
from typing import Dict, Any, List
from urllib.parse import urlparse

class IllustrationAgent:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv('STABLE_HORDE_API_KEY', '0000000000')
        self.stable_horde_url = "https://stablehorde.net/api/v2"
        
    def generate_illustrations(self, story_data: Dict[str, Any], story_id: str) -> Dict[str, Any]:
        """
        Sends prompts (derived from outline/scene) to Stable Horde API.
        Fetches image URLs → downloads into /images.
        Links image paths to scenes in JSON.
        """
        
        illustrated_story = story_data.copy()
        illustrated_story["agent"] = "illustration_agent"
        illustrated_story["illustrations_generated"] = True
        
        # Create images directory for this story
        images_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "images", story_id)
        os.makedirs(images_dir, exist_ok=True)
        
        # Process each chapter
        for chapter_idx, chapter in enumerate(illustrated_story.get("chapters", [])):
            chapter_images = []
            
            # Generate illustration for chapter
            illustration_prompt = chapter.get("illustration_prompt", "")
            if illustration_prompt:
                image_path = self._generate_and_save_image(
                    illustration_prompt, 
                    story_id, 
                    f"chapter_{chapter.get('chapter_number', chapter_idx + 1)}",
                    images_dir
                )
                
                if image_path:
                    chapter_images.append({
                        "type": "chapter_illustration",
                        "prompt": illustration_prompt,
                        "image_path": image_path,
                        "position": "chapter_header"
                    })
            
            # Generate illustrations for key scenes (optional)
            scenes = chapter.get("scenes", [])
            if len(scenes) > 1:  # Only if multiple scenes
                for scene_idx, scene in enumerate(scenes[:2]):  # Limit to 2 scenes per chapter
                    scene_prompt = self._create_scene_prompt(scene.get("text", ""), illustration_prompt)
                    scene_image_path = self._generate_and_save_image(
                        scene_prompt,
                        story_id,
                        f"chapter_{chapter.get('chapter_number', chapter_idx + 1)}_scene_{scene_idx + 1}",
                        images_dir
                    )
                    
                    if scene_image_path:
                        chapter_images.append({
                            "type": "scene_illustration",
                            "prompt": scene_prompt,
                            "image_path": scene_image_path,
                            "position": f"scene_{scene_idx + 1}",
                            "scene_number": scene.get("scene_number", scene_idx + 1)
                        })
            
            # Add images to chapter data
            chapter["illustrations"] = chapter_images
            chapter["has_illustrations"] = len(chapter_images) > 0
        
        return illustrated_story
    
    def _create_scene_prompt(self, scene_text: str, base_prompt: str) -> str:
        """Create an illustration prompt from scene text"""
        # Extract key visual elements from scene text (simplified approach)
        scene_words = scene_text.lower().split()
        
        # Look for visual keywords
        visual_keywords = []
        
        # Characters
        character_words = ["character", "person", "man", "woman", "child", "figure", "hero", "protagonist"]
        for word in character_words:
            if word in scene_words:
                visual_keywords.append("character")
                break
        
        # Settings/locations
        location_words = ["forest", "city", "room", "house", "castle", "mountain", "ocean", "desert", "space"]
        for word in location_words:
            if word in scene_words:
                visual_keywords.append(word)
        
        # Actions
        action_words = ["running", "fighting", "flying", "walking", "standing", "sitting"]
        for word in action_words:
            if word in scene_words:
                visual_keywords.append(word)
        
        # Combine with base prompt
        if visual_keywords:
            scene_elements = ", ".join(visual_keywords)
            return f"{base_prompt}, {scene_elements}"
        else:
            return base_prompt
    
    def _generate_and_save_image(self, prompt: str, story_id: str, image_name: str, images_dir: str) -> str:
        """Generate image using Stable Horde API and save locally"""
        
        try:
            # Enhance prompt for better results
            enhanced_prompt = self._enhance_prompt(prompt)
            
            # Submit generation request
            generation_id = self._submit_generation_request(enhanced_prompt)
            
            if not generation_id:
                return self._create_placeholder_image(images_dir, image_name)
            
            # Wait for generation and get image
            image_url = self._wait_for_generation(generation_id)
            
            if image_url:
                # Download and save image
                return self._download_and_save_image(image_url, images_dir, image_name)
            else:
                return self._create_placeholder_image(images_dir, image_name)
                
        except Exception as e:
            print(f"Error generating image for '{prompt}': {str(e)}")
            return self._create_placeholder_image(images_dir, image_name)
    
    def _enhance_prompt(self, prompt: str) -> str:
        """Enhance prompt for better Stable Diffusion results"""
        enhancements = [
            "high quality",
            "detailed",
            "digital art",
            "concept art style",
            "atmospheric lighting"
        ]
        
        enhanced = f"{prompt}, {', '.join(enhancements)}"
        
        # Add negative prompt elements (what to avoid)
        negative_elements = [
            "blurry",
            "low quality",
            "text",
            "watermark",
            "signature"
        ]
        
        return enhanced
    
    def _submit_generation_request(self, prompt: str) -> str:
        """Submit image generation request to Stable Horde"""
        
        # Check if we have a valid API key
        if not self.api_key or self.api_key == '0000000000':
            print("⚠️  No valid Stable Horde API key - skipping image generation")
            return None
        
        payload = {
            "prompt": prompt,
            "params": {
                "sampler_name": "k_euler",
                "cfg_scale": 7.5,
                "denoising_strength": 1.0,
                "seed": "",
                "height": 512,
                "width": 512,
                "seed_variation": 1,
                "post_processing": ["GFPGAN"],
                "karras": True,
                "tiling": False,
                "hires_fix": False,
                "clip_skip": 1,
                "steps": 25
            },
            "nsfw": False,
            "trusted_workers": True,
            "slow_workers": True,
            "censor_nsfw": True,
            "workers": [],
            "worker_blacklist": False,
            "models": ["stable_diffusion"],
            "r2": True,
            "shared": False,
            "replacement_filter": True
        }
        
        headers = {
            "Content-Type": "application/json",
            "apikey": self.api_key
        }
        
        try:
            response = requests.post(
                f"{self.stable_horde_url}/generate/async",
                json=payload,
                headers=headers,
                timeout=30
            )
            
            if response.status_code == 202:
                result = response.json()
                return result.get("id")
            else:
                print(f"⚠️  Image generation failed: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            print(f"⚠️  Image generation error: {str(e)}")
            return None
    
    def _wait_for_generation(self, generation_id: str, max_wait_time: int = 300) -> str:
        """Wait for image generation to complete and return image URL"""
        
        start_time = time.time()
        
        while time.time() - start_time < max_wait_time:
            try:
                response = requests.get(
                    f"{self.stable_horde_url}/generate/check/{generation_id}",
                    timeout=10
                )
                
                if response.status_code == 200:
                    result = response.json()
                    
                    if result.get("done", False):
                        generations = result.get("generations", [])
                        if generations and len(generations) > 0:
                            return generations[0].get("img")
                    
                    # Check if still processing
                    if not result.get("is_possible", True):
                        print("Generation not possible, breaking wait loop")
                        break
                
                # Wait before next check
                time.sleep(10)
                
            except Exception as e:
                print(f"Error checking generation status: {str(e)}")
                time.sleep(5)
        
        print(f"Generation {generation_id} timed out or failed")
        return None
    
    def _download_and_save_image(self, image_url: str, images_dir: str, image_name: str) -> str:
        """Download image from URL and save to local file"""
        
        try:
            response = requests.get(image_url, timeout=30)
            
            if response.status_code == 200:
                # Determine file extension
                parsed_url = urlparse(image_url)
                extension = ".png"  # Default to PNG
                if parsed_url.path.endswith(('.jpg', '.jpeg')):
                    extension = ".jpg"
                elif parsed_url.path.endswith('.webp'):
                    extension = ".webp"
                
                filename = f"{image_name}{extension}"
                filepath = os.path.join(images_dir, filename)
                
                with open(filepath, 'wb') as f:
                    f.write(response.content)
                
                return filepath
            else:
                print(f"Failed to download image: {response.status_code}")
                return None
                
        except Exception as e:
            print(f"Error downloading image: {str(e)}")
            return None
    
    def _create_placeholder_image(self, images_dir: str, image_name: str) -> str:
        """Create a placeholder image file when generation fails"""
        
        # Create a simple text file as placeholder
        filename = f"{image_name}_placeholder.txt"
        filepath = os.path.join(images_dir, filename)
        
        with open(filepath, 'w') as f:
            f.write(f"Placeholder for image: {image_name}\n")
            f.write("Image generation failed or was not available.\n")
            f.write(f"Generated at: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        return filepath
    
    def load_edited_story(self, edited_story_path: str) -> Dict[str, Any]:
        """Load edited story from JSON file"""
        with open(edited_story_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def save_illustrated_story(self, illustrated_story: Dict[str, Any], story_id: str) -> str:
        """Save illustrated story to JSON file"""
        stories_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "stories")
        os.makedirs(stories_dir, exist_ok=True)
        
        filename = f"{story_id}_illustrated.json"
        filepath = os.path.join(stories_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(illustrated_story, f, indent=2, ensure_ascii=False)
        
        return filepath
    
    def illustrate_from_edited_file(self, edited_story_path: str, story_id: str, api_key: str = None) -> str:
        """Complete workflow: load edited story, generate illustrations, save illustrated version"""
        if api_key:
            self.api_key = api_key
            
        edited_story = self.load_edited_story(edited_story_path)
        illustrated_story = self.generate_illustrations(edited_story, story_id)
        return self.save_illustrated_story(illustrated_story, story_id)