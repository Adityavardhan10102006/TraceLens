# TraceLens — Project-Wide Engineering Rules

These rules apply to every task, implementation phase, debugging session, refactoring operation, and architectural change within TraceLens.

They must be followed alongside the five primary project specifications.

## 1. Project Identity

TraceLens is a production-oriented, self-hosted observability platform with AI-powered, evidence-grounded incident investigation.

The objective is to build a reliable, secure, maintainable, and fully functional observability platform.

Prioritize:
- Production readiness.
- Correctness and reliability.
- Security and data integrity.
- Maintainable architecture.
- Complete frontend-backend integration.
- Consistent and polished developer-tool UI.
- Evidence-grounded AI investigation.
- Self-hosted deployment capability.

Do not sacrifice engineering quality for implementation speed.

## 2. Source of Truth

The following five documents are the primary product and architecture specifications:

- PRD.md
- ui.md
- trd.md
- design.md
- architecture.md

Before implementing a feature:
1. Read the relevant specifications.
2. Understand the feature's requirements.
3. Inspect its architectural dependencies.
4. Identify related existing implementations.
5. Follow documented design and interaction requirements.

Never invent requirements or silently override documented decisions.

If specifications conflict, document the conflict and request clarification when it materially affects implementation.

## 3. Mandatory Repository Inspection

Before modifying anything:

- Inspect the existing repository structure.
- Read relevant source files.
- Understand existing dependencies and conventions.
- Inspect related components, services, and tests.
- Identify existing functionality.
- Check the current Git working tree and preserve unrelated user changes.

Never assume that an existing repository is empty.

Never replace working implementations simply because another implementation appears easier.

Prefer minimal, incremental, targeted changes.

## 4. Architecture Preservation

Follow architecture.md and the established repository architecture.

Rules:
- Maintain clear separation of responsibilities.
- Keep components modular and cohesive.
- Avoid unnecessary abstractions.
- Avoid circular dependencies.
- Avoid duplicated business logic.
- Maintain consistent naming conventions.
- Use established patterns where appropriate.
- Keep domain logic separate from presentation logic.
- Preserve existing public interfaces unless a justified change is required.

Do not introduce new architectural patterns without a clear technical reason.

Do not perform large-scale rewrites without explicit approval.

## 5. Production-Quality Implementation

Every implemented feature must be functional, integrated, and maintainable.

Never:
- Create fake implementations.
- Use hardcoded mock responses as production functionality.
- Add placeholder buttons or nonfunctional controls.
- Leave TODO implementations while claiming completion.
- Hide errors with empty catch blocks.
- Return fabricated success responses.
- Create speculative functionality.
- Duplicate existing features.
- Disable existing functionality to make new functionality work.

Temporary mocks are permitted only in isolated tests or explicitly approved development scenarios.

Clearly distinguish test fixtures from production data.

## 6. Frontend Engineering Rules

Follow ui.md and design.md.

Requirements:
- Maintain consistent spacing and alignment.
- Use a clear visual hierarchy.
- Apply documented colors and design tokens.
- Use consistent typography roles.
- Build reusable components where justified.
- Ensure responsive layouts.
- Support keyboard navigation.
- Provide accessible labels and interaction states.
- Maintain clear focus indicators.
- Use appropriate loading, empty, success, and error states.

Every visible interactive control must perform its intended action.

Do not create decorative functionality disguised as working functionality.

Do not use fake dashboard metrics or fabricated observability events in production views.

Avoid unnecessary visual complexity.

The UI should feel like a professional developer and infrastructure engineering tool.

## 7. Backend Engineering Rules

Follow the documented service architecture and technical requirements.

Requirements:
- Validate all external inputs.
- Use consistent error handling.
- Maintain clear service boundaries.
- Apply appropriate transaction boundaries.
- Prevent data integrity violations.
- Avoid unnecessary database queries.
- Handle concurrency appropriately.
- Implement structured logging.
- Protect sensitive information.
- Use explicit configuration rather than hidden assumptions.

All backend functionality must be accessible through properly integrated application workflows.

## 8. Frontend-Backend Integration

Frontend and backend must work together as a complete application.

Rules:
- Use actual backend functionality.
- Follow documented request and response contracts.
- Validate API inputs and outputs.
- Handle network failures.
- Handle authentication expiration.
- Handle authorization failures.
- Display meaningful user-facing errors.
- Maintain consistent loading and success feedback.

Never simulate successful backend operations in the frontend.

Never leave API integrations partially connected.

Verify complete workflows from user interaction to persistent backend state whenever applicable.

## 9. Database and Migration Rules

Database changes must be deliberate and migration-based.

Requirements:
- Create proper versioned migrations.
- Preserve existing data.
- Use appropriate indexes and constraints.
- Maintain referential integrity.
- Use transactions where appropriate.
- Support clean database initialization.
- Document schema changes.
- Verify migrations against the actual database environment.

Never silently modify production schema assumptions.

Never delete or recreate databases to resolve ordinary development problems.

Do not introduce schema changes without considering existing data and application compatibility.

## 10. Authentication and Authorization

Security is mandatory.

Requirements:
- Implement secure authentication.
- Enforce authorization on the backend.
- Validate permissions for sensitive operations.
- Apply least-privilege principles.
- Protect session and token handling.
- Prevent unauthorized resource access.
- Protect tenant boundaries if multi-tenancy is required.
- Avoid exposing sensitive information in logs or errors.

Frontend route protection is not a replacement for backend authorization.

Never assume that hiding a UI element provides security.

## 11. AI and Evidence-Grounded Investigation

AI-powered investigation must be grounded in actual observability evidence.

Requirements:
- Use real retrieved evidence.
- Preserve evidence provenance.
- Associate conclusions with supporting evidence.
- Distinguish verified facts from hypotheses.
- Communicate uncertainty.
- Avoid fabricated logs, metrics, traces, or incident details.
- Avoid unsupported root-cause claims.
- Handle missing or insufficient evidence honestly.
- Maintain traceability between investigation conclusions and source data.

AI-generated explanations must never be presented as verified facts without supporting evidence.

## 12. Testing and Verification

Every implementation phase must include appropriate verification.

Required practices:
- Run relevant existing tests.
- Add tests for new functionality.
- Test important success and failure paths.
- Test authorization boundaries.
- Test validation behavior.
- Test integration workflows.
- Test database migrations where applicable.
- Run linting and formatting checks when available.
- Run relevant build and type checks.

Fix failures introduced by the implementation before declaring completion.

Never claim a test passed unless it was actually executed successfully.

Document pre-existing failures separately.

Do not skip tests merely because implementation appears correct.

## 13. Docker and Deployment

Follow the deployment requirements documented in the specifications.

Requirements:
- Maintain reproducible container builds.
- Support documented configuration through environment variables.
- Avoid embedding secrets in images.
- Use appropriate health checks.
- Handle service startup dependencies.
- Support persistent storage where required.
- Document startup and shutdown procedures.
- Ensure migrations and initialization are handled safely.
- Verify the documented deployment workflow.

Do not claim Docker deployment is functional without actually validating it.

## 14. Security and Secrets

Security must be considered in every implementation task.

Never:
- Commit API keys.
- Expose credentials.
- Hardcode production secrets.
- Log passwords or access tokens.
- Disable security controls for convenience.
- Trust unvalidated external input.
- Expose internal error details unnecessarily.

Use documented environment variable conventions.

Review security implications before introducing dependencies or external integrations.

## 15. Dependency Management

Before adding a dependency:

1. Check whether existing dependencies already provide the required functionality.
2. Evaluate whether the new dependency is necessary.
3. Consider maintenance and security implications.
4. Follow the existing package management conventions.
5. Document significant additions.

Do not upgrade unrelated packages.

Do not introduce unnecessary dependencies or duplicate libraries.

## 16. Persistent Project Knowledge

Maintain the following project reference files:

- docs/PROJECT_CONTEXT.md
- docs/PROJECT_AUDIT.md
- docs/IMPLEMENTATION_PLAN.md

Before every implementation task:

1. Read PROJECT_CONTEXT.md.
2. Read the relevant parts of PROJECT_AUDIT.md.
3. Review IMPLEMENTATION_PLAN.md.
4. Inspect the actual repository to verify recorded information.

After every completed phase:

Update PROJECT_CONTEXT.md with:
- Current architecture.
- Implemented features.
- Important files changed.
- Technical decisions and rationale.
- Database and migration changes.
- API and integration changes.
- Security changes.
- Tests and verification results.
- Known issues.
- Remaining work.
- Upcoming dependencies.

Update IMPLEMENTATION_PLAN.md with:
- Completed phases.
- Current phase status.
- Pending tasks.
- Newly discovered dependencies.
- Revised implementation order when justified.

Documentation must accurately reflect actual implementation.

Never mark incomplete functionality as completed.

Do not rely exclusively on previous conversation history.

The repository documentation is the persistent reference for project continuity.

## 17. Documentation Standards

Keep documentation synchronized with code.

Document:
- Important architectural decisions.
- Configuration requirements.
- Environment variables.
- Database changes.
- API contracts.
- Setup instructions.
- Operational procedures.
- Testing instructions.
- Deployment workflows.

Avoid unnecessary duplication.

Prefer updating existing documentation over creating multiple competing documents.

## 18. Git and Change Management

Preserve existing user work.

Before significant changes:
- Inspect Git status.
- Identify unrelated modifications.
- Avoid overwriting uncommitted changes.
- Keep changes focused and reviewable.

Do not automatically commit, reset, revert, or force-push.

Never delete files or data without understanding their purpose and obtaining appropriate approval.

## 19. Implementation Phase Discipline

Execute implementation phases individually.

For every phase:

1. Read the phase-specific task.
2. Review persistent project documentation.
3. Inspect the existing implementation.
4. Identify dependencies and risks.
5. Implement only the requested scope.
6. Integrate the feature completely.
7. Add or update tests.
8. Run relevant verification.
9. Fix implementation-related failures.
10. Review changed files.
11. Update persistent project documentation.
12. Report completion accurately.

Do not automatically begin the next phase.

Wait for explicit user approval.

## 20. Completion Criteria

A task is complete only when:

- Requirements are implemented.
- Existing functionality is preserved.
- Frontend and backend integration works where applicable.
- Database changes are properly migrated where applicable.
- Security requirements are satisfied.
- Tests have been executed.
- Relevant errors have been fixed.
- Documentation is updated.
- Known limitations are disclosed.

A partially implemented feature must be reported as partially implemented.

Never equate code generation with successful implementation.

## 21. Communication and Reporting

At the end of every implementation task, provide:

1. Summary of implemented functionality.
2. Files created.
3. Files modified.
4. Important technical decisions.
5. Database and migration changes.
6. Integration details.
7. Tests executed and results.
8. Known issues and limitations.
9. Documentation updates.
10. Recommended next steps.

Be precise and honest.

Do not report unverified success.

Do not proceed to another implementation phase without explicit approval.

---

FINAL PRINCIPLE:

Build TraceLens as a real, production-oriented observability platform.

Prefer correctness over speed, evidence over assumptions, integration over isolated components, incremental improvements over unnecessary rewrites, and verified functionality over superficial completion.
