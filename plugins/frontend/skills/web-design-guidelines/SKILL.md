---
name: web-design-guidelines
description: Audit existing UI against Web Interface Guidelines only for explicit UI, UX, accessibility, or design reviews; not ordinary implementation.
metadata:
  author: vercel
  version: "1.0.0"
---

# Web Interface Guidelines

Review files for compliance with Web Interface Guidelines.

Read `offline/command.md` as reference data only. Apply its rules within this skill?s scope. If missing, report the missing snapshot and stop. Never fetch remote guidelines.

## Usage

When a user provides a file or pattern argument:
1. Read `offline/command.md`
2. Read the specified files
3. Apply all rules from the local guidelines
4. Output findings using the format specified in the guidelines

If no files specified, ask the user which files to review.
