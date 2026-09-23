# ATLAS Demo Guide

## Objective

Demonstrate that ATLAS can inspect a real Python repository and reason about the potential impact of a software change.

## Recommended Demo Flow

### 1. Select a Repository

Use a small, understandable Python repository.

Good candidates include:

* a small ML project
* a small Flask/FastAPI project
* a small utility/application repository

Keep the first demonstrations small enough that the output can be understood live.

### 2. Analyze the Repository

ATLAS should report:

* total files
* Python files
* classes
* functions
* methods
* imports
* detectable calls
* tests
* documentation

### 3. Show the Codebase Structure

Demonstrate the relationship model:

```text
Module
 ├── Class
 │    └── Method
 └── Function
```

and dependencies:

```text
Module A
   │ imports
   ▼
Module B
```

### 4. Demonstrate a Change

Modify a method or function in a controlled repository.

Example:

```text
PaymentService.process_payment()
```

### 5. Show Impact

ATLAS should identify dependent components such as:

```text
CheckoutService.complete_order()
tests/test_checkout.py
```

where evidence supports those relationships.

### 6. Explain Evidence

Every important result should be traceable to a source location.

Example:

```text
services/checkout.py:8

CheckoutService.complete_order()
calls PaymentService.process_payment()
```

## Important Demo Rule

Do not claim that ATLAS has proven a runtime failure.

Use language such as:

* "potentially affected"
* "direct dependency"
* "indirect dependency"
* "deterministically detected"
* "AI-assisted inference"

Static analysis is evidence-based reasoning, not clairvoyance.

## Target Demo

The eventual deployed demo should follow:

```text
Repository
    ↓
Analyze
    ↓
Overview
    ↓
Codebase Graph
    ↓
Proposed Change
    ↓
Impact
    ↓
Evidence
    ↓
Finding
```
