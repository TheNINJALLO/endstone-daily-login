"""
Database module for Daily Login plugin.
Provides JSON-based persistent storage, replacing the JavaScript dynamic properties system.
"""

import json
import logging
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any, Optional, Iterator
from threading import Lock


class Database:
    """
    JSON-based database for persistent storage.
    Thread-safe with automatic file persistence.
    """
    
    def __init__(self, data_folder: Path, filename: str = "data.json", logger=None):
        """
        Initialize the database.
        
        Args:
            data_folder: Path to the plugin's data folder
            filename: Name of the JSON file to use
        """
        self._data_folder = Path(data_folder)
        self._filepath = self._data_folder / filename
        self._backup_path = self._filepath.with_suffix(self._filepath.suffix + ".bak")
        self._logger = logger if logger is not None else logging.getLogger("DailyLogin")
        self._cache: dict[str, Any] = {}
        self._lock = Lock()
        self._load()
    
    def _load(self) -> None:
        """Load validated data, recovering a previous complete save when possible."""
        with self._lock:
            self._data_folder.mkdir(parents=True, exist_ok=True)
            try:
                data = self._read_data(self._filepath)
            except (OSError, ValueError, UnicodeError) as error:
                if isinstance(error, FileNotFoundError) and not self._backup_path.exists():
                    self._cache = {}
                    return
                try:
                    data = self._read_data(self._backup_path)
                except (OSError, ValueError, UnicodeError) as backup_error:
                    raise RuntimeError(
                        f"Cannot load Daily Login data from {self._filepath}: {error}. "
                        f"No readable backup at {self._backup_path}. "
                        "Existing data was preserved; restore a valid JSON object before starting Daily Login."
                    ) from backup_error
                self._logger.warning(
                    f"Recovered Daily Login data from {self._backup_path}; "
                    f"could not read {self._filepath}: {error}"
                )
            self._cache = data

    @staticmethod
    def _read_data(path: Path) -> dict[str, Any]:
        # json.loads(bytes) accepts UTF-8/16/32, including Windows editor BOMs.
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict):
            raise ValueError("The database must contain a JSON object")
        return data

    @staticmethod
    def _atomic_write(path: Path, contents: str) -> None:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=path.parent,
                prefix=f".{path.name}.", suffix=".tmp", delete=False,
            ) as file:
                temporary = Path(file.name)
                file.write(contents)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()
    
    def _save(self, data: dict[str, Any]) -> None:
        """Replace complete files only; propagate failures instead of losing data."""
        contents = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
        self._data_folder.mkdir(parents=True, exist_ok=True)
        if self._filepath.exists() or self._backup_path.exists():
            # Back up known-good memory, including after recovery from a damaged main file.
            previous = json.dumps(self._cache, indent=2, ensure_ascii=False, allow_nan=False)
            self._atomic_write(self._backup_path, previous)
        self._atomic_write(self._filepath, contents)
        self._cache = data
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get a value by key.
        
        Args:
            key: The key to look up
            default: Value to return if key doesn't exist
            
        Returns:
            The stored value or default
        """
        with self._lock:
            return deepcopy(self._cache.get(key, default))
    
    def set(self, key: str, value: Any) -> "Database":
        """
        Set a value by key.
        
        Args:
            key: The key to store under
            value: The value to store
            
        Returns:
            Self for chaining
        """
        with self._lock:
            data = self._cache.copy()
            data[key] = deepcopy(value)
            self._save(data)
        return self
    
    def delete(self, key: str) -> bool:
        """
        Delete a key.
        
        Args:
            key: The key to delete
            
        Returns:
            True if key existed and was deleted
        """
        with self._lock:
            if key in self._cache:
                data = self._cache.copy()
                del data[key]
                self._save(data)
                return True
            return False
    
    def has(self, key: str) -> bool:
        """
        Check if a key exists.
        
        Args:
            key: The key to check
            
        Returns:
            True if key exists
        """
        with self._lock:
            return key in self._cache
    
    def clear(self) -> None:
        """Clear all data."""
        with self._lock:
            self._save({})
    
    @property
    def size(self) -> int:
        """Get the number of stored keys."""
        with self._lock:
            return len(self._cache)
    
    def keys(self) -> list[str]:
        """Get all keys."""
        with self._lock:
            return list(self._cache.keys())
    
    def values(self) -> list[Any]:
        """Get all values."""
        with self._lock:
            return deepcopy(list(self._cache.values()))
    
    def entries(self) -> list[tuple[str, Any]]:
        """Get all key-value pairs."""
        with self._lock:
            return deepcopy(list(self._cache.items()))
    
    def foreach(self, func: callable) -> None:
        """
        Execute a function for each entry.
        
        Args:
            func: Function taking (value, key, db) arguments
        """
        for key, value in self.entries():
            func(value, key, self)
    
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Iterate over entries."""
        return iter(self.entries())
    
    def __contains__(self, key: str) -> bool:
        """Support 'in' operator."""
        return self.has(key)
    
    def __len__(self) -> int:
        """Support len() function."""
        return self.size
