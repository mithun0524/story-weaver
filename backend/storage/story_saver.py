import json
import os
from typing import Dict, Any

class StorySaver:
    def __init__(self):
        self.stories_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "stories")
        self.images_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "images")
        
        # Create directories if they don't exist
        os.makedirs(self.stories_dir, exist_ok=True)
        os.makedirs(self.images_dir, exist_ok=True)
    
    def save_json(self, data: Dict[str, Any], filename: str) -> str:
        """Save data to JSON file"""
        filepath = os.path.join(self.stories_dir, filename)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        return filepath
    
    def load_json(self, filename: str) -> Dict[str, Any]:
        """Load data from JSON file"""
        filepath = os.path.join(self.stories_dir, filename)
        
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def list_story_files(self, story_id: str = None) -> Dict[str, list]:
        """List all story files, optionally filtered by story_id"""
        
        files = {
            "outlines": [],
            "drafts": [],
            "edited": [],
            "illustrated": [],
            "final": []
        }
        
        if not os.path.exists(self.stories_dir):
            return files
        
        for filename in os.listdir(self.stories_dir):
            if filename.endswith('.json'):
                if story_id and not filename.startswith(story_id):
                    continue
                
                if '_outline.json' in filename:
                    files["outlines"].append(filename)
                elif '_draft.json' in filename:
                    files["drafts"].append(filename)
                elif '_edited.json' in filename:
                    files["edited"].append(filename)
                elif '_illustrated.json' in filename:
                    files["illustrated"].append(filename)
                elif '_final.json' in filename:
                    files["final"].append(filename)
        
        return files
    
    def get_story_progress(self, story_id: str) -> Dict[str, Any]:
        """Get the progress status of a story through the pipeline"""
        
        files = self.list_story_files(story_id)
        
        progress = {
            "story_id": story_id,
            "outline_complete": len(files["outlines"]) > 0,
            "draft_complete": len(files["drafts"]) > 0,
            "editing_complete": len(files["edited"]) > 0,
            "illustration_complete": len(files["illustrated"]) > 0,
            "assembly_complete": len(files["final"]) > 0,
            "files": files
        }
        
        # Calculate completion percentage
        stages = ["outline_complete", "draft_complete", "editing_complete", "illustration_complete", "assembly_complete"]
        completed_stages = sum(1 for stage in stages if progress[stage])
        progress["completion_percentage"] = (completed_stages / len(stages)) * 100
        
        return progress
    
    def cleanup_story_files(self, story_id: str, keep_final: bool = True) -> Dict[str, int]:
        """Clean up intermediate files for a story"""
        
        files = self.list_story_files(story_id)
        deleted_count = 0
        
        # Delete intermediate files
        for file_type, file_list in files.items():
            if keep_final and file_type == "final":
                continue
                
            for filename in file_list:
                filepath = os.path.join(self.stories_dir, filename)
                try:
                    os.remove(filepath)
                    deleted_count += 1
                except Exception as e:
                    print(f"Error deleting {filename}: {str(e)}")
        
        # Clean up image directory for this story
        story_images_dir = os.path.join(self.images_dir, story_id)
        if os.path.exists(story_images_dir):
            try:
                import shutil
                shutil.rmtree(story_images_dir)
            except Exception as e:
                print(f"Error deleting image directory: {str(e)}")
        
        return {"deleted_files": deleted_count}
    
    def get_all_stories_summary(self) -> Dict[str, Any]:
        """Get summary of all stories in the system"""
        
        if not os.path.exists(self.stories_dir):
            return {"total_stories": 0, "stories": []}
        
        # Get all unique story IDs
        story_ids = set()
        for filename in os.listdir(self.stories_dir):
            if filename.endswith('.json'):
                # Extract story ID (part before first underscore)
                story_id = filename.split('_')[0]
                story_ids.add(story_id)
        
        stories_summary = []
        
        for story_id in story_ids:
            progress = self.get_story_progress(story_id)
            
            # Try to get basic info from final or most complete file
            story_info = {"story_id": story_id, "title": "Unknown", "genre": "Unknown"}
            
            # Look for final file first, then work backwards
            for file_type in ["final", "illustrated", "edited", "drafts", "outlines"]:
                if progress["files"][file_type]:
                    try:
                        filename = progress["files"][file_type][0]
                        data = self.load_json(filename)
                        story_info.update({
                            "title": data.get("title", "Unknown"),
                            "genre": data.get("genre", "Unknown"),
                            "seed_input": data.get("seed_input", ""),
                            "writing_style": data.get("writing_style", ""),
                            "creation_date": data.get("creation_date", "Unknown")
                        })
                        break
                    except Exception as e:
                        print(f"Error reading {filename}: {str(e)}")
                        continue
            
            story_info.update(progress)
            stories_summary.append(story_info)
        
        return {
            "total_stories": len(stories_summary),
            "stories": sorted(stories_summary, key=lambda x: x.get("creation_date", ""), reverse=True)
        }