"""
Code Generation Service - Phase 2
Handles AI-powered code generation for ESP32 projects
"""

import json
import re
from typing import Dict, List, Any, Optional
from database import get_db_connection
from gemini_api import GeminiAPI


class CodeGenerationService:
    """Handles code generation for ESP32 projects"""
    
    def __init__(self):
        self.gemini = GeminiAPI()
    
    def get_workbench_context(self, project_id: int) -> Dict[str, Any]:
        """
        Get complete workbench context for AI code generation.
        Includes all components, their pins, and connections.
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get project info
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {"error": "Project not found"}
            
            # Get all components in workbench with full details
            cursor.execute("""
                SELECT 
                    pc.id as instance_id,
                    pc.instance_name,
                    c.id as component_id,
                    c.name as component_name,
                    c.description,
                    c.is_controller,
                    c.library_name,
                    c.cpp_class_name,
                    c.header_file
                FROM project_components pc
                JOIN components c ON pc.component_id = c.id
                WHERE pc.project_id = ?
                ORDER BY c.is_controller DESC, pc.instance_name
            """, (project_id,))
            
            components = []
            component_map = {}
            
            for row in cursor.fetchall():
                comp_data = {
                    "instance_id": row['instance_id'],
                    "instance_name": row['instance_name'],
                    "component_id": row['component_id'],
                    "component_name": row['component_name'],
                    "description": row['description'],
                    "is_controller": bool(row['is_controller']),
                    "library_name": row['library_name'],
                    "cpp_class_name": row['cpp_class_name'],
                    "header_file": row['header_file'],
                    "pins": []
                }
                
                # Get pins for this component
                cursor.execute("""
                    SELECT label, voltage, is_input, is_output, capabilities
                    FROM pins
                    WHERE component_id = ?
                    ORDER BY label
                """, (row['component_id'],))
                
                for pin_row in cursor.fetchall():
                    comp_data['pins'].append({
                        "label": pin_row['label'],
                        "voltage": pin_row['voltage'],
                        "is_input": bool(pin_row['is_input']),
                        "is_output": bool(pin_row['is_output']),
                        "capabilities": pin_row['capabilities']
                    })
                
                components.append(comp_data)
                component_map[row['instance_id']] = comp_data
            
            # Get connections
            cursor.execute("""
                SELECT 
                    conn.id,
                    conn.from_instance_id,
                    conn.from_pin_label,
                    conn.to_instance_id,
                    conn.to_pin_label,
                    from_comp.instance_name as from_instance_name,
                    to_comp.instance_name as to_instance_name
                FROM project_connections conn
                JOIN project_components from_comp ON conn.from_instance_id = from_comp.id
                JOIN project_components to_comp ON conn.to_instance_id = to_comp.id
                WHERE conn.project_id = ?
            """, (project_id,))
            
            connections = []
            for row in cursor.fetchall():
                connections.append({
                    "from_instance": row['from_instance_name'],
                    "from_pin": row['from_pin_label'],
                    "to_instance": row['to_instance_name'],
                    "to_pin": row['to_pin_label']
                })
            
            return {
                "project_name": project_row['name'],
                "project_id": project_id,
                "components": components,
                "connections": connections,
                "component_count": len(components),
                "connection_count": len(connections)
            }
    
    def get_code_generation_prompt(self, workbench_context: Dict[str, Any]) -> str:
        """Generate the system prompt for code generation AI"""
        
        # Build component descriptions
        component_desc = []
        headers_needed = set()
        
        for comp in workbench_context['components']:
            pins_str = ", ".join([f"{p['label']}({p['capabilities']})" for p in comp['pins']])
            
            desc = f"- {comp['instance_name']} ({comp['component_name']})"
            if comp['is_controller']:
                desc += " [CONTROLLER]"
            desc += f"\n  Pins: {pins_str}"
            
            if comp['cpp_class_name']:
                desc += f"\n  C++ Class: {comp['cpp_class_name']}"
            if comp['header_file']:
                desc += f"\n  Header: {comp['header_file']}"
                headers_needed.add(comp['header_file'])
            if comp['library_name']:
                desc += f"\n  Library: {comp['library_name']}"
            
            component_desc.append(desc)
        
        # Build connection descriptions
        connection_desc = []
        for conn in workbench_context['connections']:
            connection_desc.append(
                f"- {conn['from_instance']}.{conn['from_pin']} --> {conn['to_instance']}.{conn['to_pin']}"
            )
        
        return f"""You are an expert ESP32 embedded systems programmer generating Arduino C++ code.

PROJECT: {workbench_context['project_name']}

COMPONENTS ON WORKBENCH:
{chr(10).join(component_desc)}

WIRING CONNECTIONS:
{chr(10).join(connection_desc) if connection_desc else "No connections defined yet"}

REQUIRED HEADERS:
{chr(10).join([f'#include {h}' for h in sorted(headers_needed)]) if headers_needed else "// No additional headers"}

RULES:
1. Use pin_config.h for all pin definitions (e.g., PIN_MYSERVO_SIG)
2. Pin macro format: PIN_<INSTANCE_NAME>_<PIN_LABEL> (all uppercase)
3. Initialize Serial at 115200 baud
4. Include proper error handling
5. Add helpful Serial.println() debug messages
6. Use the correct C++ classes from the component metadata
7. For components without cpp_class_name, use direct GPIO functions (pinMode, digitalWrite, analogRead, etc.)
8. Follow Arduino best practices for ESP32

RESPONSE FORMAT:
Respond with ONLY the main.cpp code content, no explanations.
Start with includes and end with the closing brace of loop().
Do NOT include markdown code fences."""
    
    def generate_code(
        self, 
        project_id: int, 
        user_requirements: str,
        additional_context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate main.cpp code for the project.
        
        Args:
            project_id: The project ID
            user_requirements: What the user wants the code to do
            additional_context: Any additional context or requirements
        
        Returns:
            Generated code and metadata
        """
        # Get workbench context
        workbench = self.get_workbench_context(project_id)
        
        if 'error' in workbench:
            return {"status": "error", "error": workbench['error']}
        
        if workbench['component_count'] == 0:
            return {
                "status": "error",
                "error": "No components in workbench. Please add components first."
            }
        
        # Build the full prompt
        system_prompt = self.get_code_generation_prompt(workbench)
        
        full_prompt = f"""{system_prompt}

USER REQUIREMENTS:
{user_requirements}

{f"ADDITIONAL CONTEXT: {additional_context}" if additional_context else ""}

Generate the complete main.cpp code:"""
        
        try:
            response = self.gemini.generate_content(
                prompt=full_prompt,
                temperature=0.2  # Low temperature for code generation
            )
            
            # Clean up the response
            code = self._clean_code_response(response)
            
            return {
                "status": "success",
                "code": code,
                "project_name": workbench['project_name'],
                "components_used": [c['instance_name'] for c in workbench['components']],
                "connections_count": workbench['connection_count']
            }
            
        except Exception as e:
            return {
                "status": "error",
                "error": f"Code generation failed: {str(e)}"
            }
    
    def _clean_code_response(self, response: str) -> str:
        """Clean up AI response to extract just the code"""
        # Remove markdown code fences if present
        code = re.sub(r'^```(?:cpp|c\+\+|arduino)?\n?', '', response, flags=re.MULTILINE)
        code = re.sub(r'\n?```$', '', code, flags=re.MULTILINE)
        
        # Ensure it starts with #include
        lines = code.strip().split('\n')
        start_idx = 0
        for i, line in enumerate(lines):
            if line.strip().startswith('#include') or line.strip().startswith('//'):
                start_idx = i
                break
        
        return '\n'.join(lines[start_idx:]).strip()
    
    def generate_pin_defines(self, project_id: int) -> Dict[str, Any]:
        """
        Generate pin definitions based on connections.
        Returns the defines that should be in pin_config.h
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT 
                    to_comp.instance_name as target_instance,
                    conn.to_pin_label as target_pin,
                    conn.from_pin_label as gpio_pin,
                    from_comp.instance_name as source_instance
                FROM project_connections conn
                JOIN project_components to_comp ON conn.to_instance_id = to_comp.id
                JOIN project_components from_comp ON conn.from_instance_id = from_comp.id
                WHERE conn.project_id = ?
                ORDER BY to_comp.instance_name, conn.to_pin_label
            """, (project_id,))
            
            defines = []
            for row in cursor.fetchall():
                macro_name = f"PIN_{row['target_instance'].upper()}_{row['target_pin'].upper()}"
                defines.append({
                    "macro": macro_name,
                    "gpio": row['gpio_pin'],
                    "comment": f"{row['target_instance']}.{row['target_pin']}"
                })
            
            return {
                "status": "success",
                "defines": defines,
                "count": len(defines)
            }


# ==================== CLI USAGE ====================

if __name__ == "__main__":
    import sys
    
    service = CodeGenerationService()
    
    if len(sys.argv) < 2:
        print("Usage: python code_generation_service.py <project_id> [requirements]")
        sys.exit(1)
    
    project_id = int(sys.argv[1])
    requirements = sys.argv[2] if len(sys.argv) > 2 else "Create a basic test program that initializes all components"
    
    print("="*60)
    print(f"🚀 CODE GENERATION SERVICE - Project {project_id}")
    print("="*60)
    
    # Get workbench context
    print("\n📦 Workbench Context:")
    context = service.get_workbench_context(project_id)
    
    if 'error' in context:
        print(f"❌ Error: {context['error']}")
        sys.exit(1)
    
    print(f"   Project: {context['project_name']}")
    print(f"   Components: {context['component_count']}")
    for comp in context['components']:
        print(f"     - {comp['instance_name']} ({comp['component_name']})")
    print(f"   Connections: {context['connection_count']}")
    
    # Generate code
    print(f"\n🤖 Generating code for: {requirements}")
    result = service.generate_code(project_id, requirements)
    
    if result['status'] == 'success':
        print("\n✅ Code generated successfully!")
        print("-"*40)
        print(result['code'])
        print("-"*40)
    else:
        print(f"\n❌ Error: {result['error']}")
