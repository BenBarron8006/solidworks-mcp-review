"""
SolidWorks Document Operations
------------------------------
Create, open, save, and manage SolidWorks documents.
"""

import os
import logging
import traceback
from typing import Optional, Dict

import win32com.client
import pythoncom

from ..constants import SwErrors, SwDocumentTypes, SwFileTypes
from ..utils import find_template
from ..docguard import write_target_problem

logger = logging.getLogger(__name__)


class DocumentOperations:
    """
    Mixin class for document operations
    
    Requires parent class to have:
    - self._sw_app: SolidWorks application object
    - self.is_connected: Connection status property
    - self.connect(): Connection method
    - self._result(): Result factory method
    - self._units: UnitConverter instance
    """
    
    def create_new_part(self) -> Dict:
        """
        Create a new part document
        
        Returns:
            Result dictionary with document info
        """
        try:
            if not self.is_connected:
                r = self.connect()
                if not r["success"]:
                    return r
            
            # Find part template
            template = find_template("part")
            if not template:
                template = ""  # Let SolidWorks use default
                logger.info("Using SolidWorks default part template")
            else:
                logger.info(f"Using template: {template}")
            
            # Create document
            doc = self._new_document(template, 0, 0, 0)
            
            if doc is None:
                return self._result(False, "Failed to create part document",
                                  SwErrors.swFileLoadError)
            
            # Set view
            try:
                doc.ShowNamedView2("*Isometric", 7)
                doc.ViewZoomtofit2()
            except:
                pass
            
            title = self._get_doc_title(doc)
            
            return self._result(True, f"Created part: {title}",
                              SwErrors.swSuccess,
                              {"name": title, "type": "Part"})
            
        except Exception as e:
            logger.error(f"Create part error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swFileLoadError)
    
    def create_new_assembly(self) -> Dict:
        """
        Create a new assembly document
        
        Returns:
            Result dictionary with document info
        """
        try:
            if not self.is_connected:
                r = self.connect()
                if not r["success"]:
                    return r
            
            template = find_template("assembly")
            if not template:
                template = ""
            
            doc = self._new_document(template, 0, 0, 0)
            
            if doc is None:
                return self._result(False, "Failed to create assembly",
                                  SwErrors.swFileLoadError)
            
            try:
                doc.ShowNamedView2("*Isometric", 7)
                doc.ViewZoomtofit2()
            except:
                pass
            
            title = self._get_doc_title(doc)
            
            return self._result(True, f"Created assembly: {title}",
                              SwErrors.swSuccess,
                              {"name": title, "type": "Assembly"})
            
        except Exception as e:
            logger.error(f"Create assembly error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swFileLoadError)
    
    def create_new_drawing(self, paper_size: str = "A4") -> Dict:
        """
        Create a new drawing document
        
        Args:
            paper_size: Paper size (A4, A3, A2, A1, Letter)
        
        Returns:
            Result dictionary with document info
        """
        try:
            if not self.is_connected:
                r = self.connect()
                if not r["success"]:
                    return r
            
            template = find_template("drawing")
            if not template:
                template = ""
            
            doc = self._new_document(template, 0, 0, 0)
            
            if doc is None:
                return self._result(False, "Failed to create drawing",
                                  SwErrors.swFileLoadError)
            
            title = self._get_doc_title(doc)
            
            return self._result(True, f"Created drawing: {title}",
                              SwErrors.swSuccess,
                              {"name": title, "type": "Drawing", "paper_size": paper_size})
            
        except Exception as e:
            logger.error(f"Create drawing error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swFileLoadError)
    
    def open_document(self, filepath: str) -> Dict:
        """
        Open an existing document
        
        Args:
            filepath: Path to SolidWorks file
        
        Returns:
            Result dictionary
        """
        try:
            if not self.is_connected:
                r = self.connect()
                if not r["success"]:
                    return r
            
            if not os.path.exists(filepath):
                return self._result(False, f"File not found: {filepath}",
                                  SwErrors.swFileNotFoundError)
            
            # Determine document type from extension
            ext = os.path.splitext(filepath)[1].lower()
            type_map = {
                ".sldprt": SwDocumentTypes.swDocPART,
                ".sldasm": SwDocumentTypes.swDocASSEMBLY,
                ".slddrw": SwDocumentTypes.swDocDRAWING,
            }
            doc_type = type_map.get(ext, SwDocumentTypes.swDocPART)

            # Already open? OpenDoc6 then hands back that document, which is usually the user's:
            # _open_existing only registers it as ours when it verifiably was not open before.
            doc, opened_here, code = self._open_existing(filepath, int(doc_type), 0)
            if doc is None or code != 0:
                return self._result(False, f"Failed to open (error {code})",
                                  SwErrors.swFileLoadError)
            already_open = not opened_here
            
            title = self._get_doc_title(doc)

            # Bring it to the front (OpenDoc6 doesn't activate an already-open file)
            try:
                act_err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                self._sw_app.ActivateDoc3(os.path.basename(filepath), False, 0, act_err)
            except Exception as e:
                logger.debug(f"ActivateDoc3 failed: {e}")
            
            if already_open:
                return self._result(True,
                    f"'{title}' was already open, or could not be shown to be newly opened, so it is treated "
                    f"as the user's own document. Do not change, save or close it; export_file a copy under "
                    f"a new name and open that.",
                    SwErrors.swSuccess, {"name": title, "path": filepath, "already_open": True})
            return self._result(True, f"Opened: {title}",
                              SwErrors.swSuccess,
                              {"name": title, "path": filepath})
            
        except Exception as e:
            logger.error(f"Open document error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swFileLoadError)
    
    def save_document(self, filepath: str = None, overwrite: bool = False) -> Dict:
        """
        Save the active document, only if this server owns it (see docguard.py).

        Args:
            filepath: Save As target (None = save in place). Save As re-points the open document at
                the new file, so it is refused for the user's documents (export_file writes a copy).
            overwrite: allow replacing an existing .sldprt/.sldasm/.slddrw file that is not open

        Returns:
            Result dictionary
        """
        try:
            doc, err = self.get_active_doc()
            if err:
                return err

            if filepath:
                filepath = os.path.abspath(filepath)
                own = self._get_doc_path(doc)
                if own and os.path.normcase(os.path.abspath(own)) == os.path.normcase(filepath):
                    return self.save_document(None)
                refusal = self._guard_refusal(doc, "save_as")
                if refusal is not None:
                    return refusal
                problem = write_target_problem(filepath, None, self._open_paths_or_none(), overwrite)
                if problem:
                    return self._result(False, problem, SwErrors.swFileSaveError)
                dir_path = os.path.dirname(filepath)
                if dir_path and not os.path.exists(dir_path):
                    os.makedirs(dir_path)
                ok, code, refusal = self._save_as(doc, filepath, overwrite=overwrite, copy=False)
                if refusal is not None:
                    return refusal
                if not ok or code != 0:
                    return self._result(False, f"Save failed (error {code})", SwErrors.swFileSaveError)
                return self._result(True, f"Saved: {filepath}", SwErrors.swSuccess,
                                    {"path": filepath, "method": "Extension.SaveAs"})

            refusal = self._save_in_place(doc)
            if refusal is not None:
                return refusal
            path = self._get_doc_path(doc)
            return self._result(True, f"Saved: {path}", SwErrors.swSuccess, {"path": path})

        except Exception as e:
            logger.error(f"Save error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swFileSaveError)
    
    def close_document(self, save: bool = False) -> Dict:
        """
        Close the active document, only if this server created or opened it (see docguard.py).
        
        Args:
            save: Save in place before closing (only for files this server wrote)
        
        Returns:
            Result dictionary
        """
        try:
            doc, err = self.get_active_doc()
            if err:
                return self._result(True, "No document to close")
            
            title = self._get_doc_title(doc)

            refusal = self._guard_refusal(doc, "close")
            if refusal is None and save:
                refusal = self._guard_refusal(doc, "save")
            if refusal is not None:
                return refusal
            
            if save:
                if not self._get_doc_path(doc):
                    return self._result(False,
                        f"'{title}' has never been saved. Use save_document with a filepath first.",
                        SwErrors.swUnknownError)
                refusal = self._save_in_place(doc)
                if refusal is not None:
                    refusal["message"] += "; document left open"
                    return refusal
            
            refusal = self._close_doc(doc)
            if refusal is not None:
                return refusal
            
            return self._result(True, f"Closed: {title}",
                              SwErrors.swSuccess, {"document": title})
            
        except Exception as e:
            logger.error(f"Close error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swUnknownError)
    
    def get_document_info(self) -> Dict:
        """
        Get information about the active document
        
        Returns:
            Result dictionary with document details
        """
        try:
            doc, err = self.get_active_doc()
            if err:
                return err
            
            type_names = {
                0: "None",
                1: "Part",
                2: "Assembly",
                3: "Drawing"
            }
            
            doc_type = doc.GetType
            title = self._get_doc_title(doc)
            path = self._get_doc_path(doc)
            
            info = {
                "title": title,
                "path": path if path else "Not saved",
                "type": type_names.get(doc_type, "Unknown"),
                "type_code": doc_type,
            }
            
            return self._result(True, f"{title} ({info['type']})",
                              SwErrors.swSuccess, info)
            
        except Exception as e:
            logger.error(f"Get info error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swUnknownError)
    
    def list_open_documents(self) -> Dict:
        """
        List all open documents
        
        Returns:
            Result dictionary with document list
        """
        try:
            if not self.is_connected:
                r = self.connect()
                if not r["success"]:
                    return r
            
            docs = []
            doc = self._sw_app.GetFirstDocument
            
            while doc:
                try:
                    title = doc.GetTitle
                    if callable(title):
                        title = title()
                    doc_type = doc.GetType
                    
                    type_names = {1: "Part", 2: "Assembly", 3: "Drawing"}
                    
                    docs.append({
                        "title": title,
                        "type": type_names.get(doc_type, "Unknown")
                    })
                except:
                    pass
                
                doc = doc.GetNext
            
            return self._result(True, f"{len(docs)} document(s) open",
                              SwErrors.swSuccess, {"documents": docs})
            
        except Exception as e:
            logger.error(f"List documents error: {e}\n{traceback.format_exc()}")
            return self._result(False, f"Error: {e}", SwErrors.swUnknownError)
