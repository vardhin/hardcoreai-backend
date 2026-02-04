"""
Onboarding Service - Phase 1
Handles beginner user onboarding and AI-assisted component selection
"""

import json
import re
from typing import Dict, List, Any, Optional
from database import get_db_connection, get_system_catalog_prompt
from gemini_api import GeminiAPI


class OnboardingService:
    """Handles the onboarding phase for new projects"""
    
    def __init__(self):
        self.gemini = GeminiAPI()
    
    def get_catalog_for_display(self) -> List[Dict[str, Any]]:
        """Get component catalog formatted for user display"""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    c.id,
                    c.name,
                    c.description,
                    c.is_controller,
                    c.library_name,
                    COUNT(p.id) as pin_count
                FROM components c
                LEFT JOIN pins p ON c.id = p.component_id
                GROUP BY c.id
                ORDER BY c.is_controller DESC, c.name
            """)
            
            components = []
            for row in cursor.fetchall():
                components.append({
                    "id": row['id'],
                    "name": row['name'],
                    "description": row['description'],
                    "is_controller": bool(row['is_controller']),
                    "library_name": row['library_name'],
                    "pin_count": row['pin_count'],
                    "category": "Controller" if row['is_controller'] else "Peripheral"
                })
            
            return components
    
    def get_onboarding_prompt(self) -> str:
        """Generate the system prompt for onboarding AI"""
        catalog_prompt = get_system_catalog_prompt()
        
        return f"""You are an ESP32 hardware project assistant helping beginners select components.

{catalog_prompt}

RULES:
1. ONLY suggest components from the catalog above
2. Always include "ESP32 DevKit V1" as the controller
3. Be practical - suggest components that work well together
4. Consider voltage compatibility (ESP32 is 3.3V logic)
5. For 5V sensors, mention if a Logic Level Converter is needed

RESPONSE FORMAT:
You MUST respond in this exact JSON format:
{{
    "project_summary": "Brief description of what the project does",
    "components": [
        {{
            "name": "EXACT component name from catalog",
            "instance_name": "suggested_instance_name",
            "purpose": "Why this component is needed"
        }}
    ],
    "notes": ["Any important notes about the setup"],
    "estimated_difficulty": "beginner|intermediate|advanced"
}}

IMPORTANT: Component names must EXACTLY match the catalog names."""
    
    def suggest_components(self, user_request: str) -> Dict[str, Any]:
        """
        Use AI to suggest components based on user's project description.
        
        Args:
            user_request: User's description of what they want to build
        
        Returns:
            Parsed component suggestions with validation
        """
        system_prompt = self.get_onboarding_prompt()
        
        full_prompt = f"""{system_prompt}

USER PROJECT REQUEST:
{user_request}

Generate the component list in the specified JSON format."""
        
        try:
            response = self.gemini.generate_content(
                prompt=full_prompt,
                temperature=0.3  # Lower temperature for more consistent output
            )
            
            # Parse the JSON response
            parsed = self._parse_ai_response(response)
            
            if parsed['status'] == 'success':
                # Validate components exist in database
                validated = self._validate_components(parsed['data'])
                return validated
            
            return parsed
            
        except Exception as e:
            return {
                "status": "error",
                "error": f"AI generation failed: {str(e)}",
                "raw_response": None
            }
    
    def _parse_ai_response(self, response: str) -> Dict[str, Any]:
        """Parse and extract JSON from AI response"""
        try:
            # Try to find JSON in the response
            json_match = re.search(r'\{[\s\S]*\}', response)
            
            if json_match:
                json_str = json_match.group()
                data = json.loads(json_str)
                
                return {
                    "status": "success",
                    "data": data,
                    "raw_response": response
                }
            else:
                return {
                    "status": "parse_error",
                    "error": "No JSON found in response",
                    "raw_response": response
                }
                
        except json.JSONDecodeError as e:
            return {
                "status": "parse_error",
                "error": f"JSON parsing failed: {str(e)}",
                "raw_response": response
            }
    
    def _validate_components(self, ai_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate that suggested components exist in database"""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            validated_components = []
            invalid_components = []
            
            for comp in ai_data.get('components', []):
                comp_name = comp.get('name', '')
                
                cursor.execute("SELECT id, name FROM components WHERE name = ?", (comp_name,))
                row = cursor.fetchone()
                
                if row:
                    validated_components.append({
                        "component_id": row['id'],
                        "name": row['name'],
                        "instance_name": comp.get('instance_name', comp_name.lower().replace(' ', '_')),
                        "purpose": comp.get('purpose', '')
                    })
                else:
                    invalid_components.append(comp_name)
            
            return {
                "status": "success" if not invalid_components else "partial_success",
                "project_summary": ai_data.get('project_summary', ''),
                "components": validated_components,
                "invalid_components": invalid_components,
                "notes": ai_data.get('notes', []),
                "estimated_difficulty": ai_data.get('estimated_difficulty', 'intermediate'),
                "raw_data": ai_data
            }
    
    def add_suggested_components_to_project(
        self, 
        project_id: int, 
        components: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Add AI-suggested components to a project's workbench.
        
        Args:
            project_id: The project ID
            components: List of validated component suggestions
        
        Returns:
            Result of adding components
        """
        from database import add_component_to_project
        
        added = []
        errors = []
        
        for comp in components:
            try:
                instance_id = add_component_to_project(
                    project_id,
                    comp['component_id'],
                    comp['instance_name']
                )
                added.append({
                    "instance_id": instance_id,
                    "name": comp['name'],
                    "instance_name": comp['instance_name']
                })
            except Exception as e:
                errors.append({
                    "component": comp['name'],
                    "error": str(e)
                })
        
        return {
            "status": "success" if not errors else "partial_success",
            "added": added,
            "errors": errors,
            "total_added": len(added)
        }


# ==================== CLI USAGE ====================

if __name__ == "__main__":
    service = OnboardingService()
    
    print("="*60)
    print("🚀 ONBOARDING SERVICE TEST")
    print("="*60)
    
    # Test catalog display
    print("\n📦 Available Components:")
    catalog = service.get_catalog_for_display()
    for comp in catalog:
        print(f"  - {comp['name']} ({comp['category']}) - {comp['pin_count']} pins")
    
    # Test AI suggestion
    print("\n🤖 Testing AI Component Suggestion...")
    user_request = "I want to make a smart home sensor that measures temperature and humidity, and displays it on a screen. It should also have a buzzer for alerts."
    
    result = service.suggest_components(user_request)
    
    if result['status'] in ['success', 'partial_success']:
        print(f"\n✅ Project: {result['project_summary']}")
        print(f"📋 Suggested Components:")
        for comp in result['components']:
            print(f"   - {comp['name']} as '{comp['instance_name']}': {comp['purpose']}")
        
        if result.get('invalid_components'):
            print(f"\n⚠️ Invalid components: {result['invalid_components']}")
        
        print(f"\n📝 Notes: {result['notes']}")
        print(f"🎯 Difficulty: {result['estimated_difficulty']}")
    else:
        print(f"\n❌ Error: {result.get('error')}")
        print(f"Raw response: {result.get('raw_response', '')[:500]}")
