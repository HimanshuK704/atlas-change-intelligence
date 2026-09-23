# ATLAS

**AI-Assisted Software Change Intelligence**

ATLAS analyzes a software repository to answer a practical engineering question:

> **Given a proposed software change, what could this change unintentionally affect?**

ATLAS is designed as an analysis engine first, with a frontend and optional AI-assisted interpretation layered on top.

## Current MVP Status

### Implemented

* Repository scanning
* Python source-file detection
* Python AST analysis
* Function and class extraction
* Method extraction
* Import extraction
* Basic call extraction
* Source locations
* Generic codebase model
* Entity model
* Relationship model
* Evidence model
* AST → codebase model builder
* Import/call relationship resolution
* Dependency-aware impact traversal
* Automated tests for the analysis foundation

### In Progress

* Human-readable impact report
* Git diff analysis
* Changed-file and changed-entity mapping
* Structured findings
* Test impact association
* Documentation impact association
* FastAPI backend
* Frontend/dashboard
* Deployment

### Planned

* Intent/requirements correlation
* AI-assisted interpretation
* More precise Python symbol resolution
* Additional language support
* Production hardening

## Core Pipeline

```text
Repository
    ↓
Repository Analysis
    ↓
Python AST Analysis
    ↓
Codebase Model
    ↓
Relationships
    ↓
Git Diff / Proposed Change
    ↓
Changed Entity
    ↓
Impact Analysis
    ↓
Tests / Documentation / Intent
    ↓
Findings
    ↓
ATLAS Report
```

## Design Principles

1. Deterministic analysis comes before AI interpretation.
2. Findings must be backed by evidence.
3. AI inference must be clearly distinguished from deterministic facts.
4. The MVP should remain local and easy to run.
5. Avoid unnecessary infrastructure and dependencies.
6. Build vertically and verify each major subsystem with tests.

## Repository Structure

```text
backend/
  app/
    api/
    analyzers/
    ai/
    core/
    database/
    graph/
    models/
    schemas/
    services/
    utils/
  tests/

docs/
examples/
tests/
```

## Development

The current implementation intentionally minimizes dependencies. Python's standard library is used heavily for repository scanning and AST analysis.

Run the test suite from the project root:

```powershell
python -m pytest backend\tests
```

## Demo Direction

The target demonstration is a small real Python repository:

```text
Select repository
      ↓
Analyze
      ↓
Show repository contents
      ↓
Show entities and relationships
      ↓
Select a changed component
      ↓
Show potentially affected components
      ↓
Show evidence and source locations
```

ATLAS is a prototype and should not be interpreted as a guarantee of runtime behavior. Static analysis can miss dynamic dispatch, reflection, generated code, and other runtime-dependent behavior.

