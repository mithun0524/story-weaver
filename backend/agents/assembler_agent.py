import json
import os
from typing import Dict, Any
from datetime import datetime

class AssemblerAgent:
    def __init__(self):
        pass
        
    def assemble_final_story(self, illustrated_story_data: Dict[str, Any], story_id: str) -> Dict[str, Any]:
        """
        Combines edited story + linked illustrations.
        Outputs one .json story object (with text + image paths).
        Optional: generate .html or .pdf for easier reading.
        """
        
        final_story = {
            "story_id": story_id,
            "title": illustrated_story_data.get("title", "Untitled Story"),
            "genre": illustrated_story_data.get("genre", "Unknown"),
            "theme": illustrated_story_data.get("theme", ""),
            "setting": illustrated_story_data.get("setting", ""),
            "main_character": illustrated_story_data.get("main_character", ""),
            "seed_input": illustrated_story_data.get("seed_input", ""),
            "writing_style": illustrated_story_data.get("writing_style", "whimsical"),
            "agent": "assembler_agent",
            "creation_date": datetime.now().isoformat(),
            "processing_chain": [
                illustrated_story_data.get("original_agent", "outline_agent"),
                "writer_agent",
                "editor_agent", 
                "illustration_agent",
                "assembler_agent"
            ],
            "models_used": {
                "outline": illustrated_story_data.get("model_used", "phi3"),
                "writer": illustrated_story_data.get("model_used", "phi3"),
                "editor": illustrated_story_data.get("model_used", "deepseek-r1:8b")
            },
            "total_word_count": illustrated_story_data.get("total_word_count", 0),
            "total_chapters": len(illustrated_story_data.get("chapters", [])),
            "has_illustrations": any(ch.get("has_illustrations", False) for ch in illustrated_story_data.get("chapters", [])),
            "chapters": []
        }
        
        # Process each chapter
        total_illustrations = 0
        for chapter in illustrated_story_data.get("chapters", []):
            assembled_chapter = self._assemble_chapter(chapter)
            final_story["chapters"].append(assembled_chapter)
            total_illustrations += len(assembled_chapter.get("illustrations", []))
        
        final_story["total_illustrations"] = total_illustrations
        
        # Generate reading metadata
        final_story["reading_metadata"] = self._generate_reading_metadata(final_story)
        
        return final_story
    
    def _assemble_chapter(self, chapter_data: Dict[str, Any]) -> Dict[str, Any]:
        """Assemble a single chapter with all its content"""
        
        assembled_chapter = {
            "chapter_number": chapter_data.get("chapter_number", 1),
            "title": chapter_data.get("title", "Untitled Chapter"),
            "summary": chapter_data.get("summary", ""),
            "word_count": chapter_data.get("word_count", 0),
            "writing_style": chapter_data.get("writing_style", ""),
            "scenes": [],
            "illustrations": chapter_data.get("illustrations", []),
            "has_illustrations": chapter_data.get("has_illustrations", False)
        }
        
        # Process scenes
        scenes = chapter_data.get("scenes", [])
        if not scenes:  # Fallback to full_text if no scenes
            full_text = chapter_data.get("full_text", "")
            if full_text:
                scenes = [{
                    "scene_number": 1,
                    "text": full_text,
                    "word_count": len(full_text.split())
                }]
        
        for scene in scenes:
            assembled_scene = self._assemble_scene(scene, assembled_chapter["illustrations"])
            assembled_chapter["scenes"].append(assembled_scene)
        
        return assembled_chapter
    
    def _assemble_scene(self, scene_data: Dict[str, Any], chapter_illustrations: list) -> Dict[str, Any]:
        """Assemble a single scene with linked illustrations"""
        
        scene_number = scene_data.get("scene_number", 1)
        
        # Find illustrations for this scene
        scene_illustrations = [
            img for img in chapter_illustrations 
            if img.get("scene_number") == scene_number or 
               img.get("position") == f"scene_{scene_number}"
        ]
        
        assembled_scene = {
            "scene_number": scene_number,
            "text": scene_data.get("text", ""),
            "word_count": scene_data.get("word_count", 0),
            "illustrations": scene_illustrations,
            "has_illustrations": len(scene_illustrations) > 0
        }
        
        return assembled_scene
    
    def _generate_reading_metadata(self, final_story: Dict[str, Any]) -> Dict[str, Any]:
        """Generate metadata for reading experience"""
        
        total_words = final_story.get("total_word_count", 0)
        average_reading_speed = 200  # words per minute
        estimated_reading_time = max(1, total_words // average_reading_speed)
        
        return {
            "estimated_reading_time_minutes": estimated_reading_time,
            "difficulty_level": self._assess_difficulty(final_story),
            "content_tags": self._generate_content_tags(final_story),
            "chapter_breakdown": [
                {
                    "chapter_number": ch.get("chapter_number", i + 1),
                    "title": ch.get("title", f"Chapter {i + 1}"),
                    "word_count": ch.get("word_count", 0),
                    "scene_count": len(ch.get("scenes", [])),
                    "illustration_count": len(ch.get("illustrations", []))
                }
                for i, ch in enumerate(final_story.get("chapters", []))
            ]
        }
    
    def _assess_difficulty(self, story_data: Dict[str, Any]) -> str:
        """Assess reading difficulty based on story characteristics"""
        
        total_words = story_data.get("total_word_count", 0)
        writing_style = story_data.get("writing_style", "").lower()
        
        if total_words < 1000:
            return "Easy"
        elif total_words < 3000:
            return "Medium"
        else:
            return "Advanced"
    
    def _generate_content_tags(self, story_data: Dict[str, Any]) -> list:
        """Generate content tags for the story"""
        
        tags = []
        
        # Add genre tag
        genre = story_data.get("genre", "").lower()
        if genre:
            tags.append(genre)
        
        # Add style tag
        style = story_data.get("writing_style", "").lower()
        if style:
            tags.append(style)
        
        # Add illustration tag
        if story_data.get("has_illustrations", False):
            tags.append("illustrated")
        
        # Add length tag
        word_count = story_data.get("total_word_count", 0)
        if word_count < 1000:
            tags.append("short story")
        elif word_count < 5000:
            tags.append("medium length")
        else:
            tags.append("long story")
        
        return tags
    
    def save_final_story(self, final_story: Dict[str, Any], story_id: str) -> str:
        """Save final assembled story to JSON file"""
        stories_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "stories")
        os.makedirs(stories_dir, exist_ok=True)
        
        filename = f"{story_id}_final.json"
        filepath = os.path.join(stories_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(final_story, f, indent=2, ensure_ascii=False)
        
        return filepath
    
    def generate_html_version(self, final_story: Dict[str, Any], story_id: str) -> str:
        """Generate HTML version for easier reading"""
        
        html_content = self._create_html_template(final_story)
        
        stories_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "stories")
        os.makedirs(stories_dir, exist_ok=True)
        
        filename = f"{story_id}_final.html"
        filepath = os.path.join(stories_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        return filepath
    
    def _create_html_template(self, story_data: Dict[str, Any]) -> str:
        """Create HTML template for story display"""
        
        title = story_data.get("title", "Untitled Story")
        genre = story_data.get("genre", "")
        theme = story_data.get("theme", "")
        setting = story_data.get("setting", "")
        writing_style = story_data.get("writing_style", "")
        
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        body {{
            font-family: 'Georgia', serif;
            line-height: 1.6;
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f9f9f9;
        }}
        .story-header {{
            text-align: center;
            margin-bottom: 40px;
            padding: 20px;
            background-color: white;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .story-title {{
            font-size: 2.5em;
            color: #2c3e50;
            margin-bottom: 10px;
        }}
        .story-metadata {{
            color: #7f8c8d;
            font-style: italic;
        }}
        .chapter {{
            background-color: white;
            margin-bottom: 30px;
            padding: 30px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .chapter-title {{
            font-size: 1.8em;
            color: #2c3e50;
            margin-bottom: 20px;
            border-bottom: 2px solid #3498db;
            padding-bottom: 10px;
        }}
        .scene {{
            margin-bottom: 25px;
            padding: 15px 0;
        }}
        .scene-text {{
            text-align: justify;
            font-size: 1.1em;
            line-height: 1.8;
        }}
        .illustration {{
            text-align: center;
            margin: 20px 0;
            padding: 15px;
            background-color: #ecf0f1;
            border-radius: 5px;
        }}
        .illustration-note {{
            color: #7f8c8d;
            font-style: italic;
            font-size: 0.9em;
        }}
        .reading-info {{
            background-color: #e8f5e8;
            padding: 15px;
            border-radius: 5px;
            margin-bottom: 20px;
        }}
    </style>
</head>
<body>
    <div class="story-header">
        <h1 class="story-title">{title}</h1>
        <div class="story-metadata">
            {f"Genre: {genre}" if genre else ""} 
            {f" | Theme: {theme}" if theme else ""}
            {f" | Setting: {setting}" if setting else ""}
            {f" | Style: {writing_style}" if writing_style else ""}
        </div>
    </div>
    
    <div class="reading-info">
        <strong>Reading Time:</strong> {story_data.get("reading_metadata", {}).get("estimated_reading_time_minutes", "?")} minutes |
        <strong>Chapters:</strong> {story_data.get("total_chapters", 0)} |
        <strong>Words:</strong> {story_data.get("total_word_count", 0)} |
        <strong>Illustrations:</strong> {story_data.get("total_illustrations", 0)}
    </div>
"""
        
        # Add chapters
        for chapter in story_data.get("chapters", []):
            chapter_number = chapter.get("chapter_number", 1)
            chapter_title = chapter.get("title", f"Chapter {chapter_number}")
            
            html += f"""
    <div class="chapter">
        <h2 class="chapter-title">Chapter {chapter_number}: {chapter_title}</h2>
"""
            
            # Add chapter illustrations
            chapter_illustrations = [img for img in chapter.get("illustrations", []) 
                                   if img.get("type") == "chapter_illustration"]
            
            for img in chapter_illustrations:
                html += f"""
        <div class="illustration">
            <div class="illustration-note">📎 Illustration: {img.get("prompt", "Chapter illustration")}</div>
            <div class="illustration-note">File: {os.path.basename(img.get("image_path", ""))}</div>
        </div>
"""
            
            # Add scenes
            for scene in chapter.get("scenes", []):
                scene_text = scene.get("text", "").replace('\n', '</p><p>')
                
                html += f"""
        <div class="scene">
            <div class="scene-text">
                <p>{scene_text}</p>
            </div>
"""
                
                # Add scene illustrations
                scene_illustrations = [img for img in chapter.get("illustrations", []) 
                                     if img.get("scene_number") == scene.get("scene_number")]
                
                for img in scene_illustrations:
                    html += f"""
            <div class="illustration">
                <div class="illustration-note">🖼️ Scene Illustration: {img.get("prompt", "Scene illustration")}</div>
                <div class="illustration-note">File: {os.path.basename(img.get("image_path", ""))}</div>
            </div>
"""
                
                html += "        </div>\n"
            
            html += "    </div>\n"
        
        html += """
</body>
</html>
"""
        
        return html
    
    def load_illustrated_story(self, illustrated_story_path: str) -> Dict[str, Any]:
        """Load illustrated story from JSON file"""
        with open(illustrated_story_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def assemble_from_illustrated_file(self, illustrated_story_path: str, story_id: str, generate_html: bool = True) -> Dict[str, str]:
        """Complete workflow: load illustrated story, assemble final version, save JSON and optionally HTML"""
        illustrated_story = self.load_illustrated_story(illustrated_story_path)
        final_story = self.assemble_final_story(illustrated_story, story_id)
        
        json_path = self.save_final_story(final_story, story_id)
        
        result = {"json_path": json_path}
        
        if generate_html:
            html_path = self.generate_html_version(final_story, story_id)
            result["html_path"] = html_path
        
        return result