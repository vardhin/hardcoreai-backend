import sqlite3
from typing import Optional, List, Dict, Any
from contextlib import contextmanager
from datetime import datetime

DATABASE_PATH = "hardware.db"

@contextmanager
def get_db_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def init_db():
    """Initialize database with updated schema including C++ metadata"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Components table with C++ metadata
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS components (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                library_name TEXT,
                description TEXT,
                is_controller BOOLEAN DEFAULT 0,
                cpp_class_name TEXT,
                header_file TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Pins table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                component_id INTEGER NOT NULL,
                label TEXT NOT NULL,
                voltage REAL,
                is_input BOOLEAN,
                is_output BOOLEAN,
                capabilities TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (component_id) REFERENCES components(id) ON DELETE CASCADE,
                UNIQUE(component_id, label)
            )
        """)
        
        # Projects table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                user_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Project components (instances)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS project_components (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                component_id INTEGER NOT NULL,
                instance_name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (component_id) REFERENCES components(id) ON DELETE CASCADE,
                UNIQUE(project_id, instance_name)
            )
        """)
        
        # Project connections (wiring)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS project_connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                from_instance_id INTEGER NOT NULL,
                from_pin_label TEXT NOT NULL,
                to_instance_id INTEGER NOT NULL,
                to_pin_label TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (from_instance_id) REFERENCES project_components(id) ON DELETE CASCADE,
                FOREIGN KEY (to_instance_id) REFERENCES project_components(id) ON DELETE CASCADE
            )
        """)
        
        conn.commit()

# ==================== COMPONENTS CRUD ====================

def create_component(name: str, library_name: Optional[str] = None, 
                    description: Optional[str] = None, 
                    is_controller: bool = False,
                    cpp_class_name: Optional[str] = None,
                    header_file: Optional[str] = None) -> int:
    """Create a new component with C++ metadata"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO components (name, library_name, description, is_controller, cpp_class_name, header_file)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (name, library_name, description, is_controller, cpp_class_name, header_file))
        return cursor.lastrowid

def get_component(component_id: int) -> Optional[Dict[str, Any]]:
    """Get component by ID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM components WHERE id = ?", (component_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_all_components() -> List[Dict[str, Any]]:
    """Get all components"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM components ORDER BY name")
        return [dict(row) for row in cursor.fetchall()]

def update_component(component_id: int, name: Optional[str] = None,
                    library_name: Optional[str] = None,
                    description: Optional[str] = None,
                    is_controller: Optional[bool] = None,
                    cpp_class_name: Optional[str] = None,
                    header_file: Optional[str] = None) -> bool:
    """Update component with C++ metadata"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        updates = []
        params = []
        
        if name is not None:
            updates.append("name = ?")
            params.append(name)
        if library_name is not None:
            updates.append("library_name = ?")
            params.append(library_name)
        if description is not None:
            updates.append("description = ?")
            params.append(description)
        if is_controller is not None:
            updates.append("is_controller = ?")
            params.append(is_controller)
        if cpp_class_name is not None:
            updates.append("cpp_class_name = ?")
            params.append(cpp_class_name)
        if header_file is not None:
            updates.append("header_file = ?")
            params.append(header_file)
        
        if not updates:
            return False
        
        params.append(component_id)
        query = f"UPDATE components SET {', '.join(updates)} WHERE id = ?"
        
        cursor.execute(query, params)
        return cursor.rowcount > 0

def delete_component(component_id: int) -> bool:
    """Delete component"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM components WHERE id = ?", (component_id,))
        return cursor.rowcount > 0

# ==================== PINS CRUD ====================

def create_pin(component_id: int, label: str, voltage: Optional[float] = None,
              is_input: Optional[bool] = None, is_output: Optional[bool] = None,
              capabilities: Optional[str] = None) -> int:
    """Create a new pin"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO pins (component_id, label, voltage, is_input, is_output, capabilities)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (component_id, label, voltage, is_input, is_output, capabilities))
        return cursor.lastrowid

def get_pin(pin_id: int) -> Optional[Dict[str, Any]]:
    """Get pin by ID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pins WHERE id = ?", (pin_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_pins_by_component(component_id: int) -> List[Dict[str, Any]]:
    """Get all pins for a component"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pins WHERE component_id = ? ORDER BY label", (component_id,))
        return [dict(row) for row in cursor.fetchall()]

def get_all_pins() -> List[Dict[str, Any]]:
    """Get all pins"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pins ORDER BY component_id, label")
        return [dict(row) for row in cursor.fetchall()]

def update_pin(pin_id: int, label: Optional[str] = None,
              voltage: Optional[float] = None,
              is_input: Optional[bool] = None,
              is_output: Optional[bool] = None,
              capabilities: Optional[str] = None) -> bool:
    """Update pin"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        updates = []
        params = []
        
        if label is not None:
            updates.append("label = ?")
            params.append(label)
        if voltage is not None:
            updates.append("voltage = ?")
            params.append(voltage)
        if is_input is not None:
            updates.append("is_input = ?")
            params.append(is_input)
        if is_output is not None:
            updates.append("is_output = ?")
            params.append(is_output)
        if capabilities is not None:
            updates.append("capabilities = ?")
            params.append(capabilities)
        
        if not updates:
            return False
        
        params.append(pin_id)
        query = f"UPDATE pins SET {', '.join(updates)} WHERE id = ?"
        
        cursor.execute(query, params)
        return cursor.rowcount > 0

def delete_pin(pin_id: int) -> bool:
    """Delete pin"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM pins WHERE id = ?", (pin_id,))
        return cursor.rowcount > 0

# ==================== CATALOG PROMPT ====================

def get_system_catalog_prompt() -> str:
    """Generate system prompt for AI with available components"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name, description FROM components ORDER BY name")
        components = cursor.fetchall()
        
        prompt = "### AVAILABLE COMPONENT CATALOG ###\n"
        prompt += "You may ONLY suggest components from this list:\n\n"
        
        for comp in components:
            desc = comp['description'] or "No description"
            prompt += f"- [{comp['name']}]: {desc}\n"
        
        return prompt

# ==================== PROJECTS CRUD ====================

def create_project(name: str, user_id: Optional[int] = None) -> int:
    """Create a new project"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO projects (name, user_id) VALUES (?, ?)", (name, user_id))
        return cursor.lastrowid

def get_project(project_id: int) -> Optional[Dict[str, Any]]:
    """Get project by ID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_all_projects(user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Get all projects, optionally filtered by user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if user_id:
            cursor.execute("SELECT * FROM projects WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
        else:
            cursor.execute("SELECT * FROM projects ORDER BY created_at DESC")
        return [dict(row) for row in cursor.fetchall()]

def update_project(project_id: int, name: Optional[str] = None, 
                   user_id: Optional[int] = None) -> bool:
    """Update project"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        updates = []
        params = []
        
        if name is not None:
            updates.append("name = ?")
            params.append(name)
        if user_id is not None:
            updates.append("user_id = ?")
            params.append(user_id)
        
        if not updates:
            return False
        
        params.append(project_id)
        query = f"UPDATE projects SET {', '.join(updates)} WHERE id = ?"
        
        cursor.execute(query, params)
        return cursor.rowcount > 0

def delete_project(project_id: int) -> bool:
    """Delete project"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        return cursor.rowcount > 0

# ==================== PROJECT COMPONENTS CRUD ====================

def add_component_to_project(project_id: int, component_id: int, 
                             instance_name: str) -> int:
    """Add component instance to project"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO project_components (project_id, component_id, instance_name)
            VALUES (?, ?, ?)
        """, (project_id, component_id, instance_name))
        return cursor.lastrowid

def add_to_workbench(project_id: int, type_name: str, instance_name: str) -> int:
    """Add component to workbench by component type name"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM components WHERE name = ?", (type_name,))
        row = cursor.fetchone()
        
        if not row:
            raise ValueError(f"Component type '{type_name}' not found")
        
        return add_component_to_project(project_id, row['id'], instance_name)

def get_project_component(instance_id: int) -> Optional[Dict[str, Any]]:
    """Get project component instance"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT pc.*, c.name as component_name, c.description, c.cpp_class_name, c.header_file
            FROM project_components pc
            JOIN components c ON pc.component_id = c.id
            WHERE pc.id = ?
        """, (instance_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_project_components(project_id: int) -> List[Dict[str, Any]]:
    """Get all component instances in project"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT pc.*, c.name as component_name, c.description, c.cpp_class_name, c.header_file
            FROM project_components pc
            JOIN components c ON pc.component_id = c.id
            WHERE pc.project_id = ?
            ORDER BY pc.instance_name
        """, (project_id,))
        return [dict(row) for row in cursor.fetchall()]

def update_project_component(instance_id: int, instance_name: Optional[str] = None) -> bool:
    """Update project component instance"""
    if instance_name is None:
        return False
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE project_components SET instance_name = ? WHERE id = ?", 
                      (instance_name, instance_id))
        return cursor.rowcount > 0

def remove_component_from_project(instance_id: int) -> bool:
    """Remove component instance from project"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM project_components WHERE id = ?", (instance_id,))
        return cursor.rowcount > 0

# ==================== PROJECT CONNECTIONS CRUD ====================

def create_connection(project_id: int, from_instance_id: int, from_pin_label: str,
                     to_instance_id: int, to_pin_label: str) -> int:
    """Create connection between component pins"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO project_connections 
            (project_id, from_instance_id, from_pin_label, to_instance_id, to_pin_label)
            VALUES (?, ?, ?, ?, ?)
        """, (project_id, from_instance_id, from_pin_label, to_instance_id, to_pin_label))
        return cursor.lastrowid

def connect_wires(project_id: int, from_instance_name: str, from_pin_label: str,
                 to_instance_name: str, to_pin_label: str) -> int:
    """Connect wires by instance names"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Get instance IDs
        cursor.execute("""
            SELECT id FROM project_components 
            WHERE project_id = ? AND instance_name = ?
        """, (project_id, from_instance_name))
        from_row = cursor.fetchone()
        
        cursor.execute("""
            SELECT id FROM project_components 
            WHERE project_id = ? AND instance_name = ?
        """, (project_id, to_instance_name))
        to_row = cursor.fetchone()
        
        if not from_row or not to_row:
            raise ValueError("Component instance not found")
        
        return create_connection(project_id, from_row['id'], from_pin_label, 
                                to_row['id'], to_pin_label)

def get_connection(connection_id: int) -> Optional[Dict[str, Any]]:
    """Get connection by ID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM project_connections WHERE id = ?", (connection_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def get_project_connections(project_id: int) -> List[Dict[str, Any]]:
    """Get all connections in project"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                conn.*,
                from_comp.instance_name as from_instance_name,
                to_comp.instance_name as to_instance_name
            FROM project_connections conn
            JOIN project_components from_comp ON conn.from_instance_id = from_comp.id
            JOIN project_components to_comp ON conn.to_instance_id = to_comp.id
            WHERE conn.project_id = ?
            ORDER BY from_comp.instance_name, conn.from_pin_label
        """, (project_id,))
        return [dict(row) for row in cursor.fetchall()]

def delete_connection(connection_id: int) -> bool:
    """Delete connection"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM project_connections WHERE id = ?", (connection_id,))
        return cursor.rowcount > 0