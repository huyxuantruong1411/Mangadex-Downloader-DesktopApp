# MangaDex Downloader Pro

A modern desktop application for searching and downloading manga from **MangaDex** with a clean GUI, multi-threaded downloads, and advanced metadata handling.

> Built with Python, CustomTkinter, and the official MangaDex API.

---

## ✨ Features

- 🔍 **Advanced Manga Search**
  - Search by title or UUID
  - Supports alternative titles (AKA)
  - Sort by relevance, rating, follows, or release year

- 🖼️ **Rich GUI**
  - Dark mode interface
  - Live cover preview
  - Clean, responsive layout using CustomTkinter

- 🌐 **Multi-language Support**
  - Automatically detects available translated languages
  - Prioritizes `vi` and `en` when available

- ⚡ **High-performance Downloading**
  - Multi-threaded image downloads
  - Chapter-by-chapter progress tracking
  - Resume-safe (skips existing chapters)

- 🧠 **Smart File Naming**
  - Sequential numbering (`001.jpg`, `002.jpg`, …)
  - Optional UUID-based filenames for safety

---

## 🖥️ Application Preview

> The app displays search results as cards with cover art, metadata, ratings, and download controls.

---

## 🏗️ Project Structure

```text
MangaDownloaderApp/
├── main.py              # GUI & application logic
├── mangadex_api.py      # MangaDex API wrapper
├── utils.py             # Helper utilities (file, image, text)
├── dump.py              # Project structure exporter (dev tool)
├── requirements.txt     # Python dependencies
└── README.md
