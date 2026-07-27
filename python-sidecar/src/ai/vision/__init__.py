"""
Vision Engine Module
Handles computer vision tasks: screen analysis, OCR, CAPTCHA detection, UI element detection
"""

import asyncio
import base64
import io
import os
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel

from loguru import logger


class VisionTask(BaseModel):
    image_base64: str
    task: str
    model: Optional[str] = None
    params: Dict[str, Any] = {}


class VisionResult(BaseModel):
    result: Dict[str, Any]
    confidence: float


class BoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int
    
    @property
    def x2(self) -> int:
        return self.x + self.width
    
    @property
    def y2(self) -> int:
        return self.y + self.height


class CaptchaDetection(BaseModel):
    bbox: BoundingBox
    confidence: float
    captcha_type: str
    screenshot_base64: str


class UIDetection(BaseModel):
    elements: List[Dict[str, Any]]
    screenshot_base64: str


class VisionBackend(ABC):
    """Abstract vision backend"""
    
    @abstractmethod
    async def analyze(self, image: np.ndarray, task: str, **kwargs) -> VisionResult:
        pass
    
    @abstractmethod
    async def detect_captcha(self, image: np.ndarray) -> Optional[CaptchaDetection]:
        pass
    
    @abstractmethod
    async def detect_ui_elements(self, image: np.ndarray) -> UIDetection:
        pass
    
    @abstractmethod
    async def extract_text(self, image: np.ndarray, lang: str = "eng") -> str:
        pass


class LocalVisionBackend(VisionBackend):
    """Local vision using OpenCV, Tesseract, EasyOCR"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.ocr_engine = config.get("ocr_engine", "tesseract")
        self.ocr_lang = config.get("ocr_language", "eng")
        self.yolo_enabled = config.get("yolo_enabled", False)
        self.yolo_model = config.get("yolo_model", "yolov8n.pt")
        
        # Initialize OCR
        self._init_ocr()
        
        # Initialize YOLO if enabled
        self.yolo = None
        if self.yolo_enabled:
            self._init_yolo()
    
    def _init_ocr(self):
        """Initialize OCR engine"""
        if self.ocr_engine == "tesseract":
            try:
                import pytesseract
                self.tesseract = pytesseract
                logger.info("Tesseract OCR initialized")
            except ImportError:
                logger.warning("pytesseract not installed, OCR disabled")
                self.tesseract = None
        elif self.ocr_engine == "easyocr":
            try:
                import easyocr
                self.easyocr_reader = easyocr.Reader([self.ocr_lang])
                logger.info("EasyOCR initialized")
            except ImportError:
                logger.warning("easyocr not installed, OCR disabled")
                self.easyocr_reader = None
    
    def _init_yolo(self):
        """Initialize YOLO for object detection"""
        try:
            from ultralytics import YOLO
            self.yolo = YOLO(self.yolo_model)
            logger.info(f"YOLO model loaded: {self.yolo_model}")
        except ImportError:
            logger.warning("ultralytics not installed, YOLO disabled")
            self.yolo = None
        except Exception as e:
            logger.warning(f"Failed to load YOLO model: {e}")
            self.yolo = None
    
    async def analyze(self, image: np.ndarray, task: str, **kwargs) -> VisionResult:
        """Analyze image for various tasks"""
        task_lower = task.lower()
        
        if "captcha" in task_lower:
            detection = await self.detect_captcha(image)
            if detection:
                return VisionResult(
                    result={"captcha_detected": True, "detection": detection.model_dump()},
                    confidence=detection.confidence
                )
            return VisionResult(result={"captcha_detected": False}, confidence=1.0)
        
        elif "text" in task_lower or "ocr" in task_lower:
            text = await self.extract_text(image)
            return VisionResult(
                result={"text": text},
                confidence=0.9 if text else 0.1
            )
        
        elif "ui" in task_lower or "element" in task_lower:
            ui = await self.detect_ui_elements(image)
            return VisionResult(
                result={"elements": ui.elements},
                confidence=0.8
            )
        
        elif "template" in task_lower or "match" in task_lower:
            template_path = kwargs.get("template")
            if template_path and os.path.exists(template_path):
                matches = self._template_match(image, template_path, kwargs.get("threshold", 0.8))
                return VisionResult(
                    result={"matches": matches},
                    confidence=0.9 if matches else 0.1
                )
            return VisionResult(result={"error": "Template not provided"}, confidence=0.0)
        
        # Default: return basic image info
        return VisionResult(
            result={
                "width": image.shape[1],
                "height": image.shape[0],
                "channels": image.shape[2] if len(image.shape) > 2 else 1,
            },
            confidence=1.0
        )
    
    async def detect_captcha(self, image: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect CAPTCHA in image using heuristics"""
        # Convert to grayscale
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        
        # Heuristic 1: Check for reCAPTCHA checkbox
        recaptcha_result = self._detect_recaptcha_checkbox(gray)
        if recaptcha_result:
            return recaptcha_result
        
        # Heuristic 2: Check for hCaptcha
        hcaptcha_result = self._detect_hcaptcha(gray)
        if hcaptcha_result:
            return hcaptcha_result
        
        # Heuristic 3: Check for image selection grid
        grid_result = self._detect_image_grid(gray)
        if grid_result:
            return grid_result
        
        # Heuristic 4: Look for common CAPTCHA patterns
        pattern_result = self._detect_captcha_patterns(gray)
        if pattern_result:
            return pattern_result
        
        return None
    
    def _detect_recaptcha_checkbox(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect reCAPTCHA checkbox"""
        # Look for the characteristic reCAPTCHA checkbox
        # This is a simplified heuristic - in production, use ML model
        try:
            # Template matching for checkbox
            # Check for iframe with reCAPTCHA
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                aspect_ratio = w / h if h > 0 else 0
                
                # reCAPTCHA checkbox is roughly square, ~30x30 to ~50x50
                if 25 < w < 60 and 25 < h < 60 and 0.8 < aspect_ratio < 1.2:
                    # Check if it's in a typical reCAPTCHA position (often top-right of forms)
                    _, buffer = cv2.imencode('.png', gray[y:y+h, x:x+w])
                    img_base64 = base64.b64encode(buffer).decode()
                    
                    return CaptchaDetection(
                        bbox=BoundingBox(x=x, y=y, width=w, height=h),
                        confidence=0.7,
                        captcha_type="recaptcha_checkbox",
                        screenshot_base64=img_base64
                    )
        except Exception:
            pass
        return None
    
    def _detect_hcaptcha(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect hCaptcha"""
        # Similar heuristic approach
        try:
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                # hCaptcha often has a specific widget size
                if 200 < w < 400 and 150 < h < 300:
                    _, buffer = cv2.imencode('.png', gray[y:y+h, x:x+w])
                    img_base64 = base64.b64encode(buffer).decode()
                    
                    return CaptchaDetection(
                        bbox=BoundingBox(x=x, y=y, width=w, height=h),
                        confidence=0.6,
                        captcha_type="hcaptcha",
                        screenshot_base64=img_base64
                    )
        except Exception:
            pass
        return None
    
    def _detect_image_grid(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect image selection grid (e.g., 'select all traffic lights')"""
        try:
            # Look for grid of similar-sized images
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Filter for rectangular contours of similar size
            rects = []
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                if 50 < w < 200 and 50 < h < 200:
                    rects.append((x, y, w, h))
            
            # Check if we have a grid pattern (3x3, 4x4, etc.)
            if len(rects) >= 9:
                # Simple grid detection - check alignment
                xs = sorted(set(r[0] for r in rects))
                ys = sorted(set(r[1] for r in rects))
                
                if len(xs) >= 3 and len(ys) >= 3:
                    # Found grid
                    x_min = min(r[0] for r in rects)
                    y_min = min(r[1] for r in rects)
                    x_max = max(r[0] + r[2] for r in rects)
                    y_max = max(r[1] + r[3] for r in rects)
                    
                    _, buffer = cv2.imencode('.png', gray[y_min:y_max, x_min:x_max])
                    img_base64 = base64.b64encode(buffer).decode()
                    
                    return CaptchaDetection(
                        bbox=BoundingBox(x=x_min, y=y_min, width=x_max-x_min, height=y_max-y_min),
                        confidence=0.8,
                        captcha_type="image_grid",
                        screenshot_base64=img_base64
                    )
        except Exception:
            pass
        return None
    
    def _detect_captcha_patterns(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect common CAPTCHA patterns"""
        # This would use ML in production
        # For now, return None
        return None
    
    def _template_match(self, image: np.ndarray, template_path: str, threshold: float = 0.8) -> List[Dict[str, Any]]:
        """Template matching"""
        try:
            template = cv2.imread(template_path, 0)
            if template is None:
                return []
            
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
            result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
            
            locations = np.where(result >= threshold)
            matches = []
            
            for pt in zip(*locations[::-1]):
                matches.append({
                    "x": int(pt[0]),
                    "y": int(pt[1]),
                    "width": template.shape[1],
                    "height": template.shape[0],
                    "confidence": float(result[pt[1], pt[0]])
                })
            
            return matches
        except Exception as e:
            logger.error(f"Template matching failed: {e}")
            return []
    
    async def detect_ui_elements(self, image: np.ndarray) -> UIDetection:
        """Detect UI elements using YOLO or heuristics"""
        elements = []
        
        if self.yolo:
            try:
                results = self.yolo(image, verbose=False)
                for r in results:
                    for box in r.boxes:
                        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                        conf = float(box.conf[0])
                        cls = int(box.cls[0])
                        class_name = self.yolo.names[cls]
                        
                        elements.append({
                            "type": class_name,
                            "bbox": {"x": int(x1), "y": int(y1), "width": int(x2-x1), "height": int(y2-y1)},
                            "confidence": conf,
                        })
            except Exception as e:
                logger.error(f"YOLO detection failed: {e}")
        
        # Fallback: Use contour detection for basic UI elements
        if not elements:
            elements = self._detect_ui_contours(image)
        
        _, buffer = cv2.imencode('.png', image)
        img_base64 = base64.b64encode(buffer).decode()
        
        return UIDetection(elements=elements, screenshot_base64=img_base64)
    
    def _detect_ui_contours(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """Basic UI element detection using contours"""
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        
        # Edge detection
        edges = cv2.Canny(gray, 50, 150)
        
        # Morphological operations to connect nearby edges
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
        
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        elements = []
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            area = cv2.contourArea(cnt)
            
            # Filter by size and aspect ratio
            if area > 100 and w > 20 and h > 10:
                # Classify by shape
                aspect_ratio = w / h
                if aspect_ratio > 5:
                    elem_type = "button" if h < 50 else "input"
                elif aspect_ratio < 0.2:
                    elem_type = "scrollbar"
                elif w > 200 and h > 100:
                    elem_type = "panel"
                else:
                    elem_type = "element"
                
                elements.append({
                    "type": elem_type,
                    "bbox": {"x": x, "y": y, "width": w, "height": h},
                    "confidence": 0.5,
                })
        
        return elements
    
    async def extract_text(self, image: np.ndarray, lang: str = "eng") -> str:
        """Extract text using OCR"""
        if self.ocr_engine == "tesseract" and self.tesseract:
            try:
                # Preprocess for better OCR
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
                # Threshold
                _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                
                text = self.tesseract.image_to_string(thresh, lang=lang)
                return text.strip()
            except Exception as e:
                logger.error(f"Tesseract OCR failed: {e}")
                return ""
        
        elif self.ocr_engine == "easyocr" and self.easyocr_reader:
            try:
                results = self.easyocr_reader.readtext(image)
                return " ".join([r[1] for r in results])
            except Exception as e:
                logger.error(f"EasyOCR failed: {e}")
                return ""
        
        return ""


class VisionEngine:
    """Main vision engine coordinating backends"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.backend: Optional[VisionBackend] = None
        self.provider_backends: Dict[str, Any] = {}  # For cloud vision APIs
    
    async def initialize(self):
        """Initialize vision backends"""
        backend_type = self.config.get("backend", "local")
        
        if backend_type == "local":
            self.backend = LocalVisionBackend(self.config.get("local", {}))
        elif backend_type == "cloud":
            # Would initialize cloud vision APIs (Google Vision, AWS Rekognition, etc.)
            pass
        
        logger.info(f"Vision engine initialized with {backend_type} backend")
    
    async def analyze(self, image_base64: str, task: str, model: Optional[str] = None) -> VisionResult:
        """Analyze image"""
        # Decode image
        image_data = base64.b64decode(image_base64)
        image = Image.open(io.BytesIO(image_data))
        image_np = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        
        if not self.backend:
            raise RuntimeError("Vision backend not initialized")
        
        return await self.backend.analyze(image_np, task, model=model)
    
    async def detect_captcha(self, image_base64: str) -> Optional[CaptchaDetection]:
        """Detect CAPTCHA in image"""
        image_data = base64.b64decode(image_base64)
        image = Image.open(io.BytesIO(image_data))
        image_np = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        
        if not self.backend:
            raise RuntimeError("Vision backend not initialized")
        
        return await self.backend.detect_captcha(image_np)
    
    async def extract_text(self, image_base64: str, lang: str = "eng") -> str:
        """Extract text from image"""
        image_data = base64.b64decode(image_base64)
        image = Image.open(io.BytesIO(image_data))
        image_np = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        
        if not self.backend:
            raise RuntimeError("Vision backend not initialized")
        
        return await self.backend.extract_text(image_np, lang)
    
    async def detect_ui_elements(self, image_base64: str) -> UIDetection:
        """Detect UI elements"""
        image_data = base64.b64decode(image_base64)
        image = Image.open(io.BytesIO(image_data))
        image_np = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        
        if not self.backend:
            raise RuntimeError("Vision backend not initialized")
        
        return await self.backend.detect_ui_elements(image_np)
    
    async def shutdown(self):
        """Shutdown vision engine"""
        self.backend = None
        logger.info("Vision engine shut down")