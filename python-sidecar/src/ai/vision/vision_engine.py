"""
Vision Engine Module
Handles computer vision tasks: OCR, UI detection, CAPTCHA detection, template matching
"""

import asyncio
import base64
import io
import os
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


class OCRResult(BaseModel):
    text: str
    confidence: float
    boxes: List[Dict[str, Any]]


class VisionEngine:
    """Main vision engine coordinating all vision tasks"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.ocr_engine = config.get("ocr_engine", "tesseract")
        self.ocr_language = config.get("ocr_language", "eng")
        self.yolo_enabled = config.get("yolo_enabled", False)
        self.yolo_model_path = config.get("yolo_model", "yolov8n.pt")
        self.captcha_detection_enabled = config.get("captcha_detection_enabled", True)
        
        # Initialize components
        self._ocr = None
        self._yolo = None
        self._tesseract_config = config.get("tesseract_config", "--psm 6")
        
        logger.info(f"VisionEngine initialized with OCR: {self.ocr_engine}, YOLO: {self.yolo_enabled}")
    
    async def initialize(self):
        """Initialize vision components"""
        await self._init_ocr()
        await self._init_yolo()
    
    async def _init_ocr(self):
        """Initialize OCR engine"""
        if self.ocr_engine == "tesseract":
            try:
                import pytesseract
                self._ocr = pytesseract
                # Test tesseract
                pytesseract.get_tesseract_version()
                logger.info("Tesseract OCR initialized")
            except Exception as e:
                logger.warning(f"Tesseract not available: {e}")
                self._ocr = None
        elif self.ocr_engine == "easyocr":
            try:
                import easyocr
                self._ocr = easyocr.Reader([self.ocr_language])
                logger.info("EasyOCR initialized")
            except Exception as e:
                logger.warning(f"EasyOCR not available: {e}")
                self._ocr = None
    
    async def _init_yolo(self):
        """Initialize YOLO for object detection"""
        if not self.yolo_enabled:
            return
        
        try:
            from ultralytics import YOLO
            self._yolo = YOLO(self.yolo_model_path)
            logger.info(f"YOLO model loaded: {self.yolo_model_path}")
        except Exception as e:
            logger.warning(f"YOLO not available: {e}")
            self._yolo = None
    
    def _decode_image(self, image_base64: str) -> np.ndarray:
        """Decode base64 image to numpy array"""
        try:
            image_data = base64.b64decode(image_base64)
            image = Image.open(io.BytesIO(image_data))
            return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        except Exception as e:
            logger.error(f"Failed to decode image: {e}")
            raise
    
    def _encode_image(self, image: np.ndarray) -> str:
        """Encode numpy array to base64"""
        _, buffer = cv2.imencode('.png', image)
        return base64.b64encode(buffer).decode()
    
    async def analyze(self, image_base64: str, task: str, model: Optional[str] = None, **kwargs) -> VisionResult:
        """Analyze image with specified task"""
        image = self._decode_image(image_base64)
        task_lower = task.lower()
        
        try:
            if "captcha" in task_lower:
                detection = await self.detect_captcha(image)
                if detection:
                    return VisionResult(
                        result={"captcha_detected": True, "detection": detection.model_dump()},
                        confidence=detection.confidence
                    )
                return VisionResult(result={"captcha_detected": False}, confidence=1.0)
            
            elif "text" in task_lower or "ocr" in task_lower:
                ocr_result = await self.extract_text(image)
                return VisionResult(
                    result={"text": ocr_result.text, "boxes": ocr_result.boxes},
                    confidence=ocr_result.confidence
                )
            
            elif "ui" in task_lower or "element" in task_lower:
                ui = await self.detect_ui_elements(image)
                return VisionResult(
                    result={"elements": ui.elements},
                    confidence=0.8
                )
            
            elif "template" in task_lower or "match" in task_lower:
                template_path = kwargs.get("template")
                threshold = kwargs.get("threshold", 0.8)
                if template_path and os.path.exists(template_path):
                    matches = self._template_match(image, template_path, threshold)
                    return VisionResult(
                        result={"matches": matches},
                        confidence=0.9 if matches else 0.1
                    )
                return VisionResult(result={"error": "Template not provided"}, confidence=0.0)
            
            elif "color" in task_lower:
                colors = self._analyze_colors(image)
                return VisionResult(result={"colors": colors}, confidence=0.9)
            
            elif "layout" in task_lower:
                layout = self._analyze_layout(image)
                return VisionResult(result={"layout": layout}, confidence=0.7)
            
            else:
                # Default: return image info
                return VisionResult(
                    result={
                        "width": image.shape[1],
                        "height": image.shape[0],
                        "channels": image.shape[2] if len(image.shape) > 2 else 1,
                    },
                    confidence=1.0
                )
        
        except Exception as e:
            logger.error(f"Vision analysis failed: {e}")
            return VisionResult(result={"error": str(e)}, confidence=0.0)
    
    async def detect_captcha(self, image: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect CAPTCHA in image"""
        if not self.captcha_detection_enabled:
            return None
        
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        
        # Try multiple detection methods
        for detector in [
            self._detect_recaptcha_v2,
            self._detect_recaptcha_v3,
            self._detect_hcaptcha,
            self._detect_image_grid,
            self._detect_text_captcha,
            self._detect_slider_captcha,
        ]:
            try:
                result = await detector(gray)
                if result:
                    return result
            except Exception as e:
                logger.debug(f"CAPTCHA detector failed: {e}")
        
        return None
    
    async def _detect_recaptcha_v2(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect reCAPTCHA v2 checkbox"""
        # Look for the characteristic checkbox
        # Template matching or contour analysis
        try:
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                aspect = w / h if h > 0 else 0
                area = cv2.contourArea(cnt)
                
                # reCAPTCHA checkbox: roughly square, 30-50px, thin border
                if 25 < w < 60 and 25 < h < 60 and 0.8 < aspect < 1.2:
                    # Check if it's a checkbox (hollow rectangle)
                    roi = gray[y:y+h, x:x+w]
                    if self._is_checkbox(roi):
                        _, buffer = cv2.imencode('.png', gray[y:y+h, x:x+w])
                        return CaptchaDetection(
                            bbox=BoundingBox(x=x, y=y, width=w, height=h),
                            confidence=0.85,
                            captcha_type="recaptcha_v2_checkbox",
                            screenshot_base64=base64.b64encode(buffer).decode()
                        )
        except Exception:
            pass
        return None
    
    def _is_checkbox(self, roi: np.ndarray) -> bool:
        """Check if ROI is a checkbox (hollow rectangle)"""
        if roi.size == 0:
            return False
        # Check border pixels vs center
        h, w = roi.shape
        border = roi[0:h//4, :].mean() + roi[3*h//4:, :].mean() + roi[:, 0:w//4].mean() + roi[:, 3*w//4:].mean()
        center = roi[h//4:3*h//4, w//4:3*w//4].mean()
        # Border should be darker than center for checkbox
        return border < center * 0.8
    
    async def _detect_recaptcha_v3(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect reCAPTCHA v3 (invisible) - harder, look for badge"""
        # reCAPTCHA v3 shows a badge in corner
        try:
            h, w = gray.shape
            # Check bottom right corner for badge
            corner = gray[h-100:h, w-100:w]
            # Look for "protected by reCAPTCHA" text via template or OCR
            # Simplified: just check for typical badge pattern
            if self._has_recaptcha_badge(corner):
                _, buffer = cv2.imencode('.png', gray[h-100:h, w-100:w])
                return CaptchaDetection(
                    bbox=BoundingBox(x=w-100, y=h-100, width=100, height=100),
                    confidence=0.6,
                    captcha_type="recaptcha_v3",
                    screenshot_base64=base64.b64encode(buffer).decode()
                )
        except Exception:
            pass
        return None
    
    def _has_recaptcha_badge(self, image: np.ndarray) -> bool:
        """Check for reCAPTCHA badge"""
        # Simplified - in production use template matching
        return False
    
    async def _detect_hcaptcha(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect hCaptcha"""
        try:
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                # hCaptcha widget typically 300x200ish
                if 250 < w < 400 and 150 < h < 300:
                    _, buffer = cv2.imencode('.png', gray[y:y+h, x:x+w])
                    return CaptchaDetection(
                        bbox=BoundingBox(x=x, y=y, width=w, height=h),
                        confidence=0.7,
                        captcha_type="hcaptcha",
                        screenshot_base64=base64.b64encode(buffer).decode()
                    )
        except Exception:
            pass
        return None
    
    async def _detect_image_grid(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect image selection grid (3x3, 4x4)"""
        try:
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Find rectangular contours of similar size
            rects = []
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                if 50 < w < 200 and 50 < h < 200:
                    rects.append((x, y, w, h))
            
            if len(rects) >= 9:  # At least 3x3 grid
                # Check grid alignment
                xs = sorted(set(r[0] for r in rects))
                ys = sorted(set(r[1] for r in rects))
                
                if len(xs) >= 3 and len(ys) >= 3:
                    # Found grid
                    x_min = min(r[0] for r in rects)
                    y_min = min(r[1] for r in rects)
                    x_max = max(r[0] + r[2] for r in rects)
                    y_max = max(r[1] + r[3] for r in rects)
                    
                    _, buffer = cv2.imencode('.png', gray[y_min:y_max, x_min:x_max])
                    return CaptchaDetection(
                        bbox=BoundingBox(x=x_min, y=y_min, width=x_max-x_min, height=y_max-y_min),
                        confidence=0.85,
                        captcha_type="image_grid",
                        screenshot_base64=base64.b64encode(buffer).decode()
                    )
        except Exception:
            pass
        return None
    
    async def _detect_text_captcha(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect text-based CAPTCHA"""
        # Look for distorted text pattern
        try:
            # High frequency noise + text-like contours
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            text_like = 0
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                aspect = w / h if h > 0 else 0
                area = cv2.contourArea(cnt)
                # Text characters: small, specific aspect ratio
                if 10 < w < 80 and 10 < h < 80 and 0.3 < aspect < 3 and area > 20:
                    text_like += 1
            
            if text_like > 5:  # Multiple character-like contours
                h, w = gray.shape
                _, buffer = cv2.imencode('.png', gray)
                return CaptchaDetection(
                    bbox=BoundingBox(x=0, y=0, width=w, height=h),
                    confidence=0.6,
                    captcha_type="text_captcha",
                    screenshot_base64=base64.b64encode(buffer).decode()
                )
        except Exception:
            pass
        return None
    
    async def _detect_slider_captcha(self, gray: np.ndarray) -> Optional[CaptchaDetection]:
        """Detect slider CAPTCHA (puzzle piece)"""
        try:
            # Look for puzzle piece shape or slider track
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            for cnt in contours:
                x, y, w, h = cv2.boundingRect(cnt)
                aspect = w / h if h > 0 else 0
                # Slider track: wide and thin, or puzzle piece
                if (w > 200 and h < 50) or (50 < w < 150 and 50 < h < 150 and aspect > 0.7):
                    _, buffer = cv2.imencode('.png', gray[y:y+h, x:x+w])
                    return CaptchaDetection(
                        bbox=BoundingBox(x=x, y=y, width=w, height=h),
                        confidence=0.65,
                        captcha_type="slider",
                        screenshot_base64=base64.b64encode(buffer).decode()
                    )
        except Exception:
            pass
        return None
    
    async def detect_ui_elements(self, image: np.ndarray) -> UIDetection:
        """Detect UI elements in image"""
        elements = []
        
        # Use YOLO if available
        if self._yolo:
            try:
                results = self._yolo(image, verbose=False)
                for r in results:
                    for box in r.boxes:
                        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                        conf = float(box.conf[0])
                        cls = int(box.cls[0])
                        class_name = self._yolo.names[cls]
                        
                        elements.append({
                            "type": class_name,
                            "bbox": {"x": int(x1), "y": int(y1), "width": int(x2-x1), "height": int(y2-y1)},
                            "confidence": conf,
                        })
            except Exception as e:
                logger.error(f"YOLO detection failed: {e}")
        
        # Fallback: contour-based detection
        if not elements:
            elements = self._detect_ui_contours(image)
        
        _, buffer = cv2.imencode('.png', image)
        img_base64 = base64.b64encode(buffer).decode()
        
        return UIDetection(elements=elements, screenshot_base64=img_base64)
    
    def _detect_ui_contours(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """Fallback UI detection using contours"""
        elements = []
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        
        # Detect buttons, inputs, etc. by shape
        edges = cv2.Canny(gray, 50, 150)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            aspect = w / h if h > 0 else 0
            area = cv2.contourArea(cnt)
            
            # Filter by size
            if w < 20 or h < 10 or w > 500 or h > 200:
                continue
            
            # Classify by shape
            if 0.8 < aspect < 1.2 and area > 100:
                elem_type = "button"
            elif aspect > 3 and h < 40:
                elem_type = "input"
            elif aspect > 1.5:
                elem_type = "button"
            else:
                elem_type = "element"
            
            elements.append({
                "type": elem_type,
                "bbox": {"x": x, "y": y, "width": w, "height": h},
                "confidence": 0.5,
            })
        
        return elements
    
    async def extract_text(self, image: np.ndarray, lang: Optional[str] = None) -> OCRResult:
        """Extract text from image using OCR"""
        lang = lang or self.ocr_language
        
        if self.ocr_engine == "tesseract" and self._ocr:
            try:
                # Preprocess for better OCR
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
                # Threshold
                _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                
                # Get detailed OCR data
                data = self._ocr.image_to_data(thresh, lang=lang, config=self._tesseract_config, output_type=self._ocr.Output.DICT)
                
                text_parts = []
                boxes = []
                
                for i in range(len(data['text'])):
                    if int(data['conf'][i]) > 30:  # Confidence threshold
                        text = data['text'][i].strip()
                        if text:
                            text_parts.append(text)
                            boxes.append({
                                "x": data['left'][i],
                                "y": data['top'][i],
                                "width": data['width'][i],
                                "height": data['height'][i],
                                "text": text,
                                "confidence": data['conf'][i] / 100.0
                            })
                
                full_text = " ".join(text_parts)
                avg_conf = sum(b["confidence"] for b in boxes) / len(boxes) if boxes else 0
                
                return OCRResult(text=full_text, confidence=avg_conf, boxes=boxes)
            
            except Exception as e:
                logger.error(f"Tesseract OCR failed: {e}")
        
        elif self.ocr_engine == "easyocr" and self._ocr:
            try:
                results = self._ocr.readtext(image)
                
                text_parts = []
                boxes = []
                
                for (bbox, text, conf) in results:
                    if conf > 0.3:
                        text_parts.append(text)
                        xs = [p[0] for p in bbox]
                        ys = [p[1] for p in bbox]
                        boxes.append({
                            "x": int(min(xs)),
                            "y": int(min(ys)),
                            "width": int(max(xs) - min(xs)),
                            "height": int(max(ys) - min(ys)),
                            "text": text,
                            "confidence": conf
                        })
                
                full_text = " ".join(text_parts)
                avg_conf = sum(b["confidence"] for b in boxes) / len(boxes) if boxes else 0
                
                return OCRResult(text=full_text, confidence=avg_conf, boxes=boxes)
            
            except Exception as e:
                logger.error(f"EasyOCR failed: {e}")
        
        return OCRResult(text="", confidence=0.0, boxes=[])
    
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
            
            h, w = template.shape
            for pt in zip(*locations[::-1]):
                matches.append({
                    "x": int(pt[0]),
                    "y": int(pt[1]),
                    "width": w,
                    "height": h,
                    "confidence": float(result[pt[1], pt[0]])
                })
            
            return matches
        except Exception as e:
            logger.error(f"Template matching failed: {e}")
            return []
    
    def _analyze_colors(self, image: np.ndarray) -> List[Dict[str, Any]]:
        """Analyze dominant colors"""
        # Resize for speed
        small = cv2.resize(image, (100, 100))
        data = small.reshape((-1, 3))
        data = np.float32(data)
        
        # K-means clustering
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0)
        _, labels, centers = cv2.kmeans(data, 5, None, criteria, 10, cv2.KMEANS_RANDOM_CENTERS)
        
        centers = np.uint8(centers)
        colors = []
        
        for i, center in enumerate(centers):
            count = np.sum(labels == i)
            percentage = count / len(labels) * 100
            colors.append({
                "rgb": center[::-1].tolist(),  # BGR to RGB
                "hex": "#{:02x}{:02x}{:02x}".format(*center[::-1]),
                "percentage": round(percentage, 1)
            })
        
        return sorted(colors, key=lambda x: x["percentage"], reverse=True)
    
    def _analyze_layout(self, image: np.ndarray) -> Dict[str, Any]:
        """Analyze page layout"""
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        h, w = gray.shape
        
        # Find horizontal and vertical lines
        horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (w//30, 1))
        vertical_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, h//30))
        
        horizontal = cv2.morphologyEx(gray, cv2.MORPH_OPEN, horizontal_kernel)
        vertical = cv2.morphologyEx(gray, cv2.MORPH_OPEN, vertical_kernel)
        
        # Find regions
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        regions = []
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            if w > 50 and h > 50:
                regions.append({"x": x, "y": y, "width": w, "height": h})
        
        return {
            "width": w,
            "height": h,
            "regions": regions[:20],  # Limit
            "has_horizontal_lines": np.any(horizontal > 0),
            "has_vertical_lines": np.any(vertical > 0),
        }
    
    async def shutdown(self):
        """Cleanup"""
        self._ocr = None
        self._yolo = None
        logger.info("Vision engine shut down")


async def main():
    """Test vision engine"""
    config = {
        "ocr_engine": "tesseract",
        "ocr_language": "eng",
        "yolo_enabled": False,
        "captcha_detection_enabled": True,
    }
    
    engine = VisionEngine(config)
    await engine.initialize()
    
    # Create test image
    test_img = np.zeros((400, 600, 3), dtype=np.uint8)
    cv2.putText(test_img, "Test CAPTCHA", (50, 200), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.rectangle(test_img, (100, 100), (150, 150), (255, 255, 255), 2)  # Checkbox-like
    
    _, buffer = cv2.imencode('.png', test_img)
    img_base64 = base64.b64encode(buffer).decode()
    
    # Test CAPTCHA detection
    result = await engine.analyze(img_base64, "detect captcha")
    print(f"CAPTCHA detection: {result.result}")
    
    # Test OCR
    result = await engine.analyze(img_base64, "extract text")
    print(f"OCR: {result.result}")
    
    await engine.shutdown()


if __name__ == "__main__":
    asyncio.run(main())