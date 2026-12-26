"""extend prompt template role for evidence verifier

Revision ID: 08fa332a3718
Revises: 0f7c1a72a867
Create Date: 2026-12-26 03:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "08fa332a3718"
down_revision: str | None = "0f7c1a72a867"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # prompt_templates also stores AgentRole and has its own CHECK constraint. The first
    # evidence-verification migration updated agent_runs; a live workflow exposed that
    # inserting the EVIDENCE_VERIFIER prompt failed here. Extend this constraint too.
    with op.batch_alter_table("prompt_templates", recreate="auto") as batch_op:
        batch_op.drop_constraint("prompt_template_role", type_="check")
        batch_op.create_check_constraint(
            "prompt_template_role",
            "role IN ('PLANNER', 'LITERATURE_ANALYST', 'HYPOTHESIS_GENERATOR', "
            "'EXPERIMENT_DESIGNER', 'RESEARCH_ANALYST', 'AUDITOR', 'REPORT_WRITER', "
            "'EVIDENCE_VERIFIER')",
        )


def downgrade() -> None:
    with op.batch_alter_table("prompt_templates", recreate="auto") as batch_op:
        batch_op.drop_constraint("prompt_template_role", type_="check")
        batch_op.create_check_constraint(
            "prompt_template_role",
            "role IN ('PLANNER', 'LITERATURE_ANALYST', 'HYPOTHESIS_GENERATOR', "
            "'EXPERIMENT_DESIGNER', 'RESEARCH_ANALYST', 'AUDITOR', 'REPORT_WRITER')",
        )
