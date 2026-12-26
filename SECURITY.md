# Security

## Report a problem
Please report it in private: use **Report a vulnerability** on the Security page of this repository. Do not open a public issue.

Most useful: anything that lets another web page, another computer or an AI make a decision, read a project, or write outside the data folder.

## What protects you
- The app listens on this computer only (`127.0.0.1`).
- It refuses requests from other web pages and for other host names.
- An AI has no command to approve, reject, undo or load files.
- Text from IFC files is shown as text only, and is marked as untrusted for an AI.

## What is not protected yet
- **There is no password.** If you start the service on a network address, each person who can reach it can open the page, read the projects and decide.
- A program that runs on your computer with your rights can act as you.
- IFC files are read by a large library outside this project. Open only files from people you trust.
- The packages have no paid signature, so Windows and Mac cannot confirm who made them.
- Projects are not encrypted on the disk.
