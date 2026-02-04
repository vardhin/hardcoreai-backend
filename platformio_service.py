"""
PlatformIO Service
Handles compilation, flashing, and serial monitoring for ESP32 projects
"""

import os
import subprocess
import threading
import queue
import time
import re
from typing import Dict, List, Any, Optional, Generator
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime


class BuildStatus(Enum):
    PENDING = "pending"
    BUILDING = "building"
    SUCCESS = "success"
    FAILED = "failed"
    UPLOADING = "uploading"
    UPLOAD_SUCCESS = "upload_success"
    UPLOAD_FAILED = "upload_failed"


@dataclass
class BuildResult:
    status: BuildStatus
    output: str = ""
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    duration: float = 0.0
    timestamp: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "output": self.output,
            "errors": self.errors,
            "warnings": self.warnings,
            "duration": self.duration,
            "timestamp": self.timestamp
        }


class PlatformIOService:
    """Handles PlatformIO operations for ESP32 projects"""
    
    def __init__(self, base_path: str = "./generated_projects"):
        self.base_path = base_path
        self.build_results: Dict[int, BuildResult] = {}
        self.serial_monitors: Dict[int, subprocess.Popen] = {}
        self.serial_queues: Dict[int, queue.Queue] = {}
    
    def _get_project_path(self, project_id: int) -> Optional[str]:
        """Get the project path from project ID"""
        from database import get_db_connection
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return None
            
            project_name = project_row['name'].replace(" ", "_")
            return os.path.join(self.base_path, project_name)
    
    def check_platformio_installed(self) -> Dict[str, Any]:
        """Check if PlatformIO CLI is installed"""
        try:
            result = subprocess.run(
                ["pio", "--version"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                version = result.stdout.strip()
                return {
                    "installed": True,
                    "version": version,
                    "message": f"PlatformIO CLI found: {version}"
                }
            else:
                return {
                    "installed": False,
                    "version": None,
                    "message": "PlatformIO CLI not found or not working"
                }
        except FileNotFoundError:
            return {
                "installed": False,
                "version": None,
                "message": "PlatformIO CLI not installed. Install with: pip install platformio"
            }
        except subprocess.TimeoutExpired:
            return {
                "installed": False,
                "version": None,
                "message": "PlatformIO CLI timed out"
            }
    
    def list_serial_ports(self) -> Dict[str, Any]:
        """List available serial ports"""
        try:
            result = subprocess.run(
                ["pio", "device", "list", "--json-output"],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                import json
                devices = json.loads(result.stdout) if result.stdout else []
                
                # Filter for likely ESP32 devices
                esp_devices = []
                all_devices = []
                
                for device in devices:
                    port_info = {
                        "port": device.get("port", ""),
                        "description": device.get("description", ""),
                        "hardware_id": device.get("hwid", "")
                    }
                    all_devices.append(port_info)
                    
                    # Check if it's likely an ESP32
                    desc_lower = port_info["description"].lower()
                    hwid_lower = port_info["hardware_id"].lower()
                    
                    if any(x in desc_lower or x in hwid_lower for x in 
                           ["cp210", "ch340", "ch341", "ftdi", "silicon labs", "esp32", "usb serial"]):
                        esp_devices.append(port_info)
                
                return {
                    "status": "success",
                    "all_ports": all_devices,
                    "esp32_likely": esp_devices,
                    "count": len(all_devices)
                }
            else:
                return {
                    "status": "error",
                    "error": result.stderr,
                    "all_ports": [],
                    "esp32_likely": []
                }
                
        except Exception as e:
            return {
                "status": "error",
                "error": str(e),
                "all_ports": [],
                "esp32_likely": []
            }
    
    def compile_project(self, project_id: int, verbose: bool = False) -> BuildResult:
        """
        Compile/build a PlatformIO project.
        
        Args:
            project_id: The project ID
            verbose: Whether to include verbose output
        
        Returns:
            BuildResult with compilation status and output
        """
        project_path = self._get_project_path(project_id)
        
        if not project_path:
            return BuildResult(
                status=BuildStatus.FAILED,
                errors=["Project not found"],
                timestamp=datetime.now().isoformat()
            )
        
        if not os.path.exists(project_path):
            return BuildResult(
                status=BuildStatus.FAILED,
                errors=[f"Project directory not found: {project_path}"],
                timestamp=datetime.now().isoformat()
            )
        
        # Check for platformio.ini
        if not os.path.exists(os.path.join(project_path, "platformio.ini")):
            return BuildResult(
                status=BuildStatus.FAILED,
                errors=["platformio.ini not found. Generate project first."],
                timestamp=datetime.now().isoformat()
            )
        
        # Start build
        start_time = time.time()
        self.build_results[project_id] = BuildResult(
            status=BuildStatus.BUILDING,
            timestamp=datetime.now().isoformat()
        )
        
        cmd = ["pio", "run"]
        if verbose:
            cmd.append("-v")
        
        try:
            result = subprocess.run(
                cmd,
                cwd=project_path,
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )
            
            duration = time.time() - start_time
            output = result.stdout + "\n" + result.stderr
            
            # Parse errors and warnings
            errors = self._parse_errors(output)
            warnings = self._parse_warnings(output)
            
            if result.returncode == 0:
                build_result = BuildResult(
                    status=BuildStatus.SUCCESS,
                    output=output,
                    errors=[],
                    warnings=warnings,
                    duration=duration,
                    timestamp=datetime.now().isoformat()
                )
            else:
                build_result = BuildResult(
                    status=BuildStatus.FAILED,
                    output=output,
                    errors=errors,
                    warnings=warnings,
                    duration=duration,
                    timestamp=datetime.now().isoformat()
                )
            
            self.build_results[project_id] = build_result
            return build_result
            
        except subprocess.TimeoutExpired:
            build_result = BuildResult(
                status=BuildStatus.FAILED,
                errors=["Build timed out after 5 minutes"],
                duration=300.0,
                timestamp=datetime.now().isoformat()
            )
            self.build_results[project_id] = build_result
            return build_result
            
        except Exception as e:
            build_result = BuildResult(
                status=BuildStatus.FAILED,
                errors=[f"Build error: {str(e)}"],
                timestamp=datetime.now().isoformat()
            )
            self.build_results[project_id] = build_result
            return build_result
    
    def upload_project(
        self, 
        project_id: int, 
        port: Optional[str] = None
    ) -> BuildResult:
        """
        Upload/flash a compiled project to ESP32.
        
        Args:
            project_id: The project ID
            port: Serial port (auto-detect if None)
        
        Returns:
            BuildResult with upload status
        """
        project_path = self._get_project_path(project_id)
        
        if not project_path:
            return BuildResult(
                status=BuildStatus.UPLOAD_FAILED,
                errors=["Project not found"],
                timestamp=datetime.now().isoformat()
            )
        
        # Build command
        cmd = ["pio", "run", "--target", "upload"]
        if port:
            cmd.extend(["--upload-port", port])
        
        start_time = time.time()
        self.build_results[project_id] = BuildResult(
            status=BuildStatus.UPLOADING,
            timestamp=datetime.now().isoformat()
        )
        
        try:
            result = subprocess.run(
                cmd,
                cwd=project_path,
                capture_output=True,
                text=True,
                timeout=120  # 2 minute timeout for upload
            )
            
            duration = time.time() - start_time
            output = result.stdout + "\n" + result.stderr
            errors = self._parse_errors(output)
            
            if result.returncode == 0:
                build_result = BuildResult(
                    status=BuildStatus.UPLOAD_SUCCESS,
                    output=output,
                    errors=[],
                    duration=duration,
                    timestamp=datetime.now().isoformat()
                )
            else:
                build_result = BuildResult(
                    status=BuildStatus.UPLOAD_FAILED,
                    output=output,
                    errors=errors if errors else ["Upload failed. Check connection and port."],
                    duration=duration,
                    timestamp=datetime.now().isoformat()
                )
            
            self.build_results[project_id] = build_result
            return build_result
            
        except subprocess.TimeoutExpired:
            return BuildResult(
                status=BuildStatus.UPLOAD_FAILED,
                errors=["Upload timed out. Check if ESP32 is connected and in flash mode."],
                duration=120.0,
                timestamp=datetime.now().isoformat()
            )
        except Exception as e:
            return BuildResult(
                status=BuildStatus.UPLOAD_FAILED,
                errors=[f"Upload error: {str(e)}"],
                timestamp=datetime.now().isoformat()
            )
    
    def compile_and_upload(
        self, 
        project_id: int, 
        port: Optional[str] = None
    ) -> BuildResult:
        """
        Compile and upload in one step (most common operation).
        
        Args:
            project_id: The project ID
            port: Serial port (auto-detect if None)
        
        Returns:
            BuildResult with final status
        """
        # First compile
        compile_result = self.compile_project(project_id)
        
        if compile_result.status != BuildStatus.SUCCESS:
            return compile_result
        
        # Then upload
        upload_result = self.upload_project(project_id, port)
        
        # Combine results
        upload_result.output = compile_result.output + "\n---UPLOAD---\n" + upload_result.output
        upload_result.warnings = compile_result.warnings + upload_result.warnings
        upload_result.duration = compile_result.duration + upload_result.duration
        
        return upload_result
    
    def clean_project(self, project_id: int) -> Dict[str, Any]:
        """Clean build artifacts"""
        project_path = self._get_project_path(project_id)
        
        if not project_path:
            return {"status": "error", "error": "Project not found"}
        
        try:
            result = subprocess.run(
                ["pio", "run", "--target", "clean"],
                cwd=project_path,
                capture_output=True,
                text=True,
                timeout=60
            )
            
            if result.returncode == 0:
                return {
                    "status": "success",
                    "message": "Build artifacts cleaned",
                    "output": result.stdout
                }
            else:
                return {
                    "status": "error",
                    "error": result.stderr,
                    "output": result.stdout
                }
                
        except Exception as e:
            return {"status": "error", "error": str(e)}
    
    def start_serial_monitor(
        self, 
        project_id: int, 
        port: Optional[str] = None,
        baud_rate: int = 115200
    ) -> Dict[str, Any]:
        """
        Start serial monitor for a project.
        Note: This starts a background process. Use get_serial_output to read.
        
        Args:
            project_id: The project ID
            port: Serial port (auto-detect if None)
            baud_rate: Baud rate (default 115200)
        
        Returns:
            Status of monitor start
        """
        # Stop existing monitor if any
        self.stop_serial_monitor(project_id)
        
        project_path = self._get_project_path(project_id)
        
        if not project_path:
            return {"status": "error", "error": "Project not found"}
        
        cmd = ["pio", "device", "monitor", "--baud", str(baud_rate)]
        if port:
            cmd.extend(["--port", port])
        
        try:
            # Create queue for output
            self.serial_queues[project_id] = queue.Queue()
            
            # Start process
            process = subprocess.Popen(
                cmd,
                cwd=project_path,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            
            self.serial_monitors[project_id] = process
            
            # Start reader thread
            def reader():
                try:
                    for line in process.stdout:
                        self.serial_queues[project_id].put(line)
                except:
                    pass
            
            thread = threading.Thread(target=reader, daemon=True)
            thread.start()
            
            return {
                "status": "success",
                "message": "Serial monitor started",
                "pid": process.pid
            }
            
        except Exception as e:
            return {"status": "error", "error": str(e)}
    
    def get_serial_output(
        self, 
        project_id: int, 
        timeout: float = 0.1,
        max_lines: int = 100
    ) -> Dict[str, Any]:
        """
        Get buffered serial output.
        
        Args:
            project_id: The project ID
            timeout: How long to wait for more output
            max_lines: Maximum lines to return
        
        Returns:
            Serial output lines
        """
        if project_id not in self.serial_queues:
            return {
                "status": "error",
                "error": "Serial monitor not running",
                "lines": []
            }
        
        lines = []
        q = self.serial_queues[project_id]
        
        try:
            while len(lines) < max_lines:
                try:
                    line = q.get(timeout=timeout)
                    lines.append(line.rstrip())
                except queue.Empty:
                    break
            
            return {
                "status": "success",
                "lines": lines,
                "count": len(lines)
            }
            
        except Exception as e:
            return {
                "status": "error",
                "error": str(e),
                "lines": lines
            }
    
    def stop_serial_monitor(self, project_id: int) -> Dict[str, Any]:
        """Stop serial monitor for a project"""
        if project_id in self.serial_monitors:
            try:
                self.serial_monitors[project_id].terminate()
                self.serial_monitors[project_id].wait(timeout=5)
            except:
                try:
                    self.serial_monitors[project_id].kill()
                except:
                    pass
            
            del self.serial_monitors[project_id]
            
            if project_id in self.serial_queues:
                del self.serial_queues[project_id]
            
            return {"status": "success", "message": "Serial monitor stopped"}
        
        return {"status": "success", "message": "No monitor was running"}
    
    def get_build_status(self, project_id: int) -> Dict[str, Any]:
        """Get the last build status for a project"""
        if project_id in self.build_results:
            return {
                "status": "success",
                "build": self.build_results[project_id].to_dict()
            }
        
        return {
            "status": "success",
            "build": None,
            "message": "No build history"
        }
    
    def _parse_errors(self, output: str) -> List[str]:
        """Parse compilation errors from output"""
        errors = []
        
        # Common error patterns
        patterns = [
            r"^(.+?):(\d+):(\d+): error: (.+)$",  # GCC style
            r"^Error: (.+)$",  # Generic error
            r"^fatal error: (.+)$",  # Fatal error
            r"^\*\*\* \[.+\] Error (\d+)",  # Make error
        ]
        
        for line in output.split('\n'):
            line = line.strip()
            for pattern in patterns:
                match = re.match(pattern, line, re.IGNORECASE)
                if match:
                    errors.append(line)
                    break
        
        # Also look for "error:" anywhere in line
        for line in output.split('\n'):
            if 'error:' in line.lower() and line not in errors:
                errors.append(line.strip())
        
        return errors[:20]  # Limit to 20 errors
    
    def _parse_warnings(self, output: str) -> List[str]:
        """Parse compilation warnings from output"""
        warnings = []
        
        for line in output.split('\n'):
            line = line.strip()
            if 'warning:' in line.lower():
                warnings.append(line)
        
        return warnings[:20]  # Limit to 20 warnings
    
    def get_build_size(self, project_id: int) -> Dict[str, Any]:
        """Get the firmware size information"""
        project_path = self._get_project_path(project_id)
        
        if not project_path:
            return {"status": "error", "error": "Project not found"}
        
        try:
            result = subprocess.run(
                ["pio", "run", "--target", "size"],
                cwd=project_path,
                capture_output=True,
                text=True,
                timeout=60
            )
            
            # Parse size information
            output = result.stdout
            
            # Look for memory usage
            flash_match = re.search(r"Flash:\s*\[=*\s*\]\s*([\d.]+)%\s*\(used\s+(\d+)\s+bytes", output)
            ram_match = re.search(r"RAM:\s*\[=*\s*\]\s*([\d.]+)%\s*\(used\s+(\d+)\s+bytes", output)
            
            size_info = {
                "status": "success",
                "raw_output": output
            }
            
            if flash_match:
                size_info["flash_percent"] = float(flash_match.group(1))
                size_info["flash_bytes"] = int(flash_match.group(2))
            
            if ram_match:
                size_info["ram_percent"] = float(ram_match.group(1))
                size_info["ram_bytes"] = int(ram_match.group(2))
            
            return size_info
            
        except Exception as e:
            return {"status": "error", "error": str(e)}


# ==================== CLI USAGE ====================

if __name__ == "__main__":
    import sys
    
    service = PlatformIOService()
    
    print("="*60)
    print("🔧 PLATFORMIO SERVICE TEST")
    print("="*60)
    
    # Check PlatformIO installation
    print("\n📋 Checking PlatformIO installation...")
    pio_check = service.check_platformio_installed()
    print(f"   {pio_check['message']}")
    
    if not pio_check['installed']:
        print("\n❌ PlatformIO not installed. Install with:")
        print("   pip install platformio")
        sys.exit(1)
    
    # List serial ports
    print("\n🔌 Listing serial ports...")
    ports = service.list_serial_ports()
    print(f"   Found {ports['count']} ports")
    for port in ports.get('esp32_likely', []):
        print(f"   ✅ {port['port']} - {port['description']}")
    
    # Build project if ID provided
    if len(sys.argv) > 1:
        project_id = int(sys.argv[1])
        
        print(f"\n🔨 Building project {project_id}...")
        result = service.compile_project(project_id)
        
        print(f"   Status: {result.status.value}")
        print(f"   Duration: {result.duration:.2f}s")
        
        if result.errors:
            print(f"   ❌ Errors:")
            for err in result.errors[:5]:
                print(f"      {err[:100]}")
        
        if result.warnings:
            print(f"   ⚠️ Warnings: {len(result.warnings)}")
        
        if result.status == BuildStatus.SUCCESS:
            print("\n✅ Build successful!")
            
            # Ask about upload
            if len(sys.argv) > 2 and sys.argv[2] == "--upload":
                port = sys.argv[3] if len(sys.argv) > 3 else None
                print(f"\n📤 Uploading to ESP32...")
                upload_result = service.upload_project(project_id, port)
                print(f"   Status: {upload_result.status.value}")
                
                if upload_result.status == BuildStatus.UPLOAD_SUCCESS:
                    print("   ✅ Upload successful!")
                else:
                    print(f"   ❌ Upload failed: {upload_result.errors}")
