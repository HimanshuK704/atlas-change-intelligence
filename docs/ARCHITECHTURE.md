# ATLAS Architecture

## 1. Purpose

ATLAS is an AI-assisted software change intelligence system. Its core job is to connect a proposed software change with the structure and dependencies of an existing codebase.

The initial implementation focuses on Python repositories.

## 2. High-Level Architecture

```text
Frontend
   │
   ▼
FastAPI
   │
   ▼
Application Services
   │
   ▼
Analysis Engine
   ├── Repository Scanner
   ├── Python AST Analyzer
   ├── Codebase Builder
   ├── Relationship Resolver
   ├── Change Analyzer
   └── Impact Analyzer
   │
   ▼
Codebase Model
   │
   ├── Entities
   ├── Relationships
   └── Evidence
   │
   ▼
Findings / Reports
```

AI is deliberately separated from the deterministic analysis engine.

## 3. Repository Scanner

The scanner discovers files in a repository while ignoring common generated, dependency, cache, and version-control directories.

The first supported source language is Python.

## 4. Python AST Analyzer

Python's built-in `ast` module is used to extract deterministic structural information:

* modules
* imports
* classes
* functions
* methods
* docstrings
* source locations
* detectable calls
* inheritance

The analyzer does not attempt to infer runtime behavior that cannot be supported by source evidence.

## 5. Codebase Model

The generic model separates language-specific parsing from later analysis.

### Entity

```text
id
type
name
file_path
line_start
line_end
metadata
```

### Relationship

```text
id
source_entity_id
target_entity_id
type
evidence[]
```

### Evidence

```text
type
description
file_path
line_start
line_end
entity_id
```

This allows findings to point back to source evidence.

## 6. Relationship Types

Initial relationship types:

* `contains`
* `imports`
* `calls`
* `inherits`

Planned:

* `tests`
* `documents`
* `exposes`

## 7. Impact Analysis

Impact analysis starts from a changed entity and traverses reverse dependency relationships to identify components that may be affected.

Impact is classified into:

* direct impact
* indirect impact

The engine should explain why an entity was included rather than treating every connected component as a risk.

## 8. AI Boundary

AI is not responsible for:

* file discovery
* AST parsing
* Git diff parsing
* basic dependency extraction
* source locations

AI may later assist with:

* semantic interpretation
* requirements/document comparison
* intent analysis
* explanation
* summarization

AI-generated findings must be marked as AI-assisted/inferred.
