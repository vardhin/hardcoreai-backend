from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from contextlib import asynccontextmanager
import database as db

# Import services
from onboarding_service import OnboardingService
from code_generation_service import CodeGenerationService
from error_resolution_service import ErrorResolutionService
from project_manager import ProjectManager
from platformio_service import PlatformIOService

# Initialize services
onboarding_service = OnboardingService()
code_service = CodeGenerationService()
error_service = ErrorResolutionService()
project_manager = ProjectManager()
platformio_service = PlatformIOService()

# Initialize database on startup using lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("🔧 Initializing database...")
    db.init_db()
    print("✅ Database initialized")
    yield
    # Shutdown (nothing to do)
    pass

# Initialize FastAPI app with lifespan
app = FastAPI(
    title="HardcoreAI Hardware API",
    description="REST API for hardware component catalog and project management",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== REQUEST MODELS ====================

class ComponentCreate(BaseModel):
    name: str
    library_name: Optional[str] = None
    description: Optional[str] = None
    is_controller: bool = False
    cpp_class_name: Optional[str] = None
    header_file: Optional[str] = None

class ComponentUpdate(BaseModel):
    name: Optional[str] = None
    library_name: Optional[str] = None
    description: Optional[str] = None
    is_controller: Optional[bool] = None
    cpp_class_name: Optional[str] = None
    header_file: Optional[str] = None

class PinCreate(BaseModel):
    component_id: int
    label: str
    voltage: Optional[float] = None
    is_input: Optional[bool] = None
    is_output: Optional[bool] = None
    capabilities: Optional[str] = None

class PinUpdate(BaseModel):
    label: Optional[str] = None
    voltage: Optional[float] = None
    is_input: Optional[bool] = None
    is_output: Optional[bool] = None
    capabilities: Optional[str] = None

class ProjectCreate(BaseModel):
    name: str
    user_id: Optional[int] = None

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    user_id: Optional[int] = None

class ProjectComponentAdd(BaseModel):
    component_id: int
    instance_name: str

class WorkbenchAdd(BaseModel):
    type_name: str
    instance_name: str

class ProjectComponentUpdate(BaseModel):
    instance_name: str

class ConnectionCreate(BaseModel):
    from_instance_id: int
    from_pin_label: str
    to_instance_id: int
    to_pin_label: str

class WireConnect(BaseModel):
    from_instance_name: str
    from_pin_label: str
    to_instance_name: str
    to_pin_label: str

# ==================== PHASE 1: ONBOARDING MODELS ====================

class OnboardingRequest(BaseModel):
    """Request for AI-assisted component selection"""
    project_description: str = Field(..., description="What the user wants to build")
    
class ComponentSuggestionApply(BaseModel):
    """Apply AI-suggested components to a project"""
    project_id: int
    components: List[Dict[str, Any]]

# ==================== PHASE 2: CODE GENERATION MODELS ====================

class CodeGenerationRequest(BaseModel):
    """Request for AI code generation"""
    user_requirements: str = Field(..., description="What the code should do")
    additional_context: Optional[str] = None

class CodeUpdateRequest(BaseModel):
    """Update main.cpp manually"""
    code: str = Field(..., description="The new code content")

# ==================== PHASE 3: ERROR RESOLUTION MODELS ====================

class ErrorResolutionRequest(BaseModel):
    """Request for AI error resolution"""
    error_message: str = Field(..., description="The compilation or runtime error")

class ApplyFixesRequest(BaseModel):
    """Apply AI-suggested fixes"""
    fixes: List[Dict[str, Any]]

# ==================== PROJECT GENERATION MODELS ====================

class FullProjectRequest(BaseModel):
    """Create a complete PlatformIO project"""
    user_requirements: str = Field(..., description="What the code should do")
    generate_code: bool = Field(True, description="Whether to generate AI code")

# ==================== PLATFORMIO MODELS ====================

class CompileRequest(BaseModel):
    """Request for compilation"""
    verbose: bool = Field(False, description="Include verbose output")

class UploadRequest(BaseModel):
    """Request for flashing to ESP32"""
    port: Optional[str] = Field(None, description="Serial port (auto-detect if not specified)")

class SerialMonitorRequest(BaseModel):
    """Request for serial monitor"""
    port: Optional[str] = Field(None, description="Serial port")
    baud_rate: int = Field(115200, description="Baud rate")

# ==================== HEALTH CHECK ====================

@app.get("/", tags=["Health"])
async def root():
    return {
        "message": "HardcoreAI Hardware API",
        "status": "online",
        "version": "1.0.0"
    }

@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy"}

# ==================== COMPONENTS ENDPOINTS ====================

@app.post("/components", status_code=status.HTTP_201_CREATED, tags=["Components"])
async def create_component(component: ComponentCreate):
    try:
        component_id = db.create_component(
            component.name,
            component.library_name,
            component.description,
            component.is_controller,
            component.cpp_class_name,
            component.header_file
        )
        return {"id": component_id, "message": "Component created successfully"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/components", tags=["Components"])
async def get_all_components():
    return db.get_all_components()

@app.get("/components/{component_id}", tags=["Components"])
async def get_component(component_id: int):
    component = db.get_component(component_id)
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")
    return component

@app.put("/components/{component_id}", tags=["Components"])
async def update_component(component_id: int, component: ComponentUpdate):
    success = db.update_component(
        component_id,
        component.name,
        component.library_name,
        component.description,
        component.is_controller,
        component.cpp_class_name,
        component.header_file
    )
    if not success:
        raise HTTPException(status_code=404, detail="Component not found")
    return {"message": "Component updated successfully"}

@app.delete("/components/{component_id}", tags=["Components"])
async def delete_component(component_id: int):
    success = db.delete_component(component_id)
    if not success:
        raise HTTPException(status_code=404, detail="Component not found")
    return {"message": "Component deleted successfully"}

# ==================== PINS ENDPOINTS ====================

@app.post("/pins", status_code=status.HTTP_201_CREATED, tags=["Pins"])
async def create_pin(pin: PinCreate):
    try:
        pin_id = db.create_pin(
            pin.component_id,
            pin.label,
            pin.voltage,
            pin.is_input,
            pin.is_output,
            pin.capabilities
        )
        return {"id": pin_id, "message": "Pin created successfully"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/pins", tags=["Pins"])
async def get_all_pins():
    return db.get_all_pins()

@app.get("/pins/{pin_id}", tags=["Pins"])
async def get_pin(pin_id: int):
    pin = db.get_pin(pin_id)
    if not pin:
        raise HTTPException(status_code=404, detail="Pin not found")
    return pin

@app.get("/components/{component_id}/pins", tags=["Pins"])
async def get_component_pins(component_id: int):
    return db.get_pins_by_component(component_id)

@app.put("/pins/{pin_id}", tags=["Pins"])
async def update_pin(pin_id: int, pin: PinUpdate):
    success = db.update_pin(
        pin_id,
        pin.label,
        pin.voltage,
        pin.is_input,
        pin.is_output,
        pin.capabilities
    )
    if not success:
        raise HTTPException(status_code=404, detail="Pin not found")
    return {"message": "Pin updated successfully"}

@app.delete("/pins/{pin_id}", tags=["Pins"])
async def delete_pin(pin_id: int):
    success = db.delete_pin(pin_id)
    if not success:
        raise HTTPException(status_code=404, detail="Pin not found")
    return {"message": "Pin deleted successfully"}

# ==================== CATALOG PROMPT ====================

@app.get("/catalog/prompt", tags=["Catalog"])
async def get_catalog_prompt():
    return {"prompt": db.get_system_catalog_prompt()}

# ==================== PROJECTS ENDPOINTS ====================

@app.post("/projects", status_code=status.HTTP_201_CREATED, tags=["Projects"])
async def create_project(project: ProjectCreate):
    try:
        project_id = db.create_project(project.name, project.user_id)
        return {"id": project_id, "message": "Project created successfully"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/projects", tags=["Projects"])
async def get_all_projects(user_id: Optional[int] = None):
    return db.get_all_projects(user_id)

@app.get("/projects/{project_id}", tags=["Projects"])
async def get_project(project_id: int):
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project

@app.put("/projects/{project_id}", tags=["Projects"])
async def update_project(project_id: int, project: ProjectUpdate):
    success = db.update_project(project_id, project.name, project.user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"message": "Project updated successfully"}

@app.delete("/projects/{project_id}", tags=["Projects"])
async def delete_project(project_id: int):
    success = db.delete_project(project_id)
    if not success:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"message": "Project deleted successfully"}

# ==================== PROJECT COMPONENTS ENDPOINTS ====================

@app.post("/projects/{project_id}/components", status_code=status.HTTP_201_CREATED, tags=["Project Components"])
async def add_component_to_project(project_id: int, component: WorkbenchAdd):
    try:
        instance_id = db.add_to_workbench(project_id, component.type_name, component.instance_name)
        return {"id": instance_id, "message": "Component added to project"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/projects/{project_id}/components", tags=["Project Components"])
async def get_project_components(project_id: int):
    return db.get_project_components(project_id)

@app.get("/project-components/{instance_id}", tags=["Project Components"])
async def get_project_component(instance_id: int):
    component = db.get_project_component(instance_id)
    if not component:
        raise HTTPException(status_code=404, detail="Project component not found")
    return component

@app.put("/project-components/{instance_id}", tags=["Project Components"])
async def update_project_component(instance_id: int, component: ProjectComponentUpdate):
    success = db.update_project_component(instance_id, component.instance_name)
    if not success:
        raise HTTPException(status_code=404, detail="Project component not found")
    return {"message": "Project component updated successfully"}

@app.delete("/project-components/{instance_id}", tags=["Project Components"])
async def remove_component_from_project(instance_id: int):
    success = db.remove_component_from_project(instance_id)
    if not success:
        raise HTTPException(status_code=404, detail="Project component not found")
    return {"message": "Component removed from project"}

# ==================== PROJECT CONNECTIONS ENDPOINTS ====================

@app.post("/projects/{project_id}/connections", status_code=status.HTTP_201_CREATED, tags=["Connections"])
async def create_connection(project_id: int, connection: WireConnect):
    try:
        connection_id = db.connect_wires(
            project_id,
            connection.from_instance_name,
            connection.from_pin_label,
            connection.to_instance_name,
            connection.to_pin_label
        )
        return {"id": connection_id, "message": "Connection created successfully"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/projects/{project_id}/connections/validate", tags=["Connections"])
async def validate_connection(project_id: int, connection: WireConnect):
    # Validation logic can be implemented here
    return {"valid": True, "message": "Connection is valid"}

@app.get("/projects/{project_id}/connections", tags=["Connections"])
async def get_project_connections(project_id: int):
    return db.get_project_connections(project_id)

@app.get("/connections/{connection_id}", tags=["Connections"])
async def get_connection(connection_id: int):
    connection = db.get_connection(connection_id)
    if not connection:
        raise HTTPException(status_code=404, detail="Connection not found")
    return connection

@app.delete("/connections/{connection_id}", tags=["Connections"])
async def delete_connection(connection_id: int):
    success = db.delete_connection(connection_id)
    if not success:
        raise HTTPException(status_code=404, detail="Connection not found")
    return {"message": "Connection deleted successfully"}

# ==================== COMPLETE PROJECT VIEW ====================

@app.get("/projects/{project_id}/complete", tags=["Projects"])
async def get_complete_project(project_id: int):
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    components = db.get_project_components(project_id)
    connections = db.get_project_connections(project_id)
    
    return {
        "project": project,
        "components": components,
        "connections": connections
    }

# ==================== PHASE 1: ONBOARDING ENDPOINTS ====================

@app.get("/onboarding/catalog", tags=["Onboarding"])
async def get_onboarding_catalog():
    """Get component catalog formatted for user display"""
    return onboarding_service.get_catalog_for_display()

@app.post("/onboarding/suggest", tags=["Onboarding"])
async def suggest_components(request: OnboardingRequest):
    """
    AI-assisted component selection for beginners.
    Provide a project description and get suggested components.
    """
    try:
        result = onboarding_service.suggest_components(request.project_description)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/onboarding/apply", tags=["Onboarding"])
async def apply_suggestions(request: ComponentSuggestionApply):
    """Apply AI-suggested components to a project workbench"""
    try:
        result = onboarding_service.add_suggested_components_to_project(
            request.project_id,
            request.components
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# ==================== PHASE 2: CODE GENERATION ENDPOINTS ====================

@app.get("/projects/{project_id}/workbench-context", tags=["Code Generation"])
async def get_workbench_context(project_id: int):
    """Get the current workbench context for code generation"""
    context = code_service.get_workbench_context(project_id)
    if 'error' in context:
        raise HTTPException(status_code=404, detail=context['error'])
    return context

@app.post("/projects/{project_id}/generate-code", tags=["Code Generation"])
async def generate_code(project_id: int, request: CodeGenerationRequest):
    """
    Generate main.cpp code using AI based on workbench components.
    Requires components to be added to the project first.
    """
    try:
        result = code_service.generate_code(
            project_id,
            request.user_requirements,
            request.additional_context
        )
        
        if result['status'] == 'error':
            raise HTTPException(status_code=400, detail=result['error'])
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/projects/{project_id}/code", tags=["Code Generation"])
async def update_code(project_id: int, request: CodeUpdateRequest):
    """Update main.cpp manually"""
    try:
        result = project_manager.update_main_cpp(project_id, request.code)
        if result['status'] == 'error':
            raise HTTPException(status_code=400, detail=result['error'])
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==================== PHASE 3: ERROR RESOLUTION ENDPOINTS ====================

@app.post("/projects/{project_id}/resolve-error", tags=["Error Resolution"])
async def resolve_error(project_id: int, request: ErrorResolutionRequest):
    """
    AI-assisted error resolution.
    Provide the error message and get suggested fixes.
    """
    try:
        result = error_service.resolve_error(project_id, request.error_message)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/projects/{project_id}/apply-fixes", tags=["Error Resolution"])
async def apply_fixes(project_id: int, request: ApplyFixesRequest):
    """Apply AI-suggested fixes to project files"""
    try:
        result = error_service.apply_fixes(project_id, request.fixes)
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/error-patterns", tags=["Error Resolution"])
async def get_error_patterns():
    """Get common error patterns and quick fixes"""
    return error_service.get_common_error_patterns()

@app.post("/categorize-error", tags=["Error Resolution"])
async def categorize_error(request: ErrorResolutionRequest):
    """Categorize an error message for faster resolution"""
    return error_service.categorize_error(request.error_message)

# ==================== PROJECT GENERATION ENDPOINTS ====================

@app.post("/projects/{project_id}/generate", tags=["Project Generation"])
async def generate_full_project(project_id: int, request: FullProjectRequest):
    """
    Generate complete PlatformIO project with all files.
    Creates: platformio.ini, pin_config.h, main.cpp, README.md
    """
    try:
        result = project_manager.create_full_project(
            project_id,
            request.user_requirements,
            request.generate_code
        )
        
        if result['status'] == 'error':
            raise HTTPException(status_code=400, detail=result['error'])
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/projects/{project_id}/regenerate-configs", tags=["Project Generation"])
async def regenerate_configs(project_id: int):
    """
    Regenerate configuration files after connection changes.
    Updates: platformio.ini, pin_config.h, README.md
    Does NOT modify main.cpp
    """
    try:
        result = project_manager.regenerate_configs(project_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/projects/{project_id}/status", tags=["Project Generation"])
async def get_project_status(project_id: int):
    """Get the status of generated project files"""
    result = project_manager.get_project_status(project_id)
    if result['status'] == 'error':
        raise HTTPException(status_code=404, detail=result['error'])
    return result

@app.get("/projects/{project_id}/files", tags=["Project Generation"])
async def get_project_files(project_id: int):
    """Get all project files content"""
    result = error_service.get_project_files(project_id)
    if 'error' in result and result.get('status') != 'success':
        raise HTTPException(status_code=404, detail=result['error'])
    return result

# ==================== PLATFORMIO ENDPOINTS ====================

@app.get("/platformio/status", tags=["PlatformIO"])
async def check_platformio():
    """Check if PlatformIO CLI is installed"""
    return platformio_service.check_platformio_installed()

@app.get("/platformio/ports", tags=["PlatformIO"])
async def list_serial_ports():
    """List available serial ports (auto-detects likely ESP32 devices)"""
    return platformio_service.list_serial_ports()

@app.post("/projects/{project_id}/compile", tags=["PlatformIO"])
async def compile_project(project_id: int, request: Optional[CompileRequest] = None):
    """
    Compile the project. Must generate project first.
    Returns compilation status, errors, and warnings.
    """
    verbose = request.verbose if request else False
    result = platformio_service.compile_project(project_id, verbose)
    return result.to_dict()

@app.post("/projects/{project_id}/upload", tags=["PlatformIO"])
async def upload_project(project_id: int, request: Optional[UploadRequest] = None):
    """
    Upload/flash compiled project to ESP32.
    Auto-detects port if not specified.
    """
    port = request.port if request else None
    result = platformio_service.upload_project(project_id, port)
    return result.to_dict()

@app.post("/projects/{project_id}/flash", tags=["PlatformIO"])
async def compile_and_upload(project_id: int, request: Optional[UploadRequest] = None):
    """
    Compile and upload in one step (the 'Flash' button).
    This is the most common operation.
    """
    port = request.port if request else None
    result = platformio_service.compile_and_upload(project_id, port)
    return result.to_dict()

@app.post("/projects/{project_id}/clean", tags=["PlatformIO"])
async def clean_project(project_id: int):
    """Clean build artifacts for the project"""
    return platformio_service.clean_project(project_id)

@app.get("/projects/{project_id}/build-status", tags=["PlatformIO"])
async def get_build_status(project_id: int):
    """Get the last build/upload status for a project"""
    return platformio_service.get_build_status(project_id)

@app.get("/projects/{project_id}/build-size", tags=["PlatformIO"])
async def get_build_size(project_id: int):
    """Get firmware size information (flash and RAM usage)"""
    return platformio_service.get_build_size(project_id)

@app.post("/projects/{project_id}/serial/start", tags=["PlatformIO"])
async def start_serial_monitor(project_id: int, request: Optional[SerialMonitorRequest] = None):
    """
    Start serial monitor for the project.
    Use /serial/output to read the output.
    """
    port = request.port if request else None
    baud_rate = request.baud_rate if request else 115200
    return platformio_service.start_serial_monitor(project_id, port, baud_rate)

@app.get("/projects/{project_id}/serial/output", tags=["PlatformIO"])
async def get_serial_output(project_id: int, max_lines: int = 100):
    """Get buffered serial output from running monitor"""
    return platformio_service.get_serial_output(project_id, max_lines=max_lines)

@app.post("/projects/{project_id}/serial/stop", tags=["PlatformIO"])
async def stop_serial_monitor(project_id: int):
    """Stop the serial monitor for the project"""
    return platformio_service.stop_serial_monitor(project_id)

# ==================== RUN SERVER ====================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)