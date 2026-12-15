"""Offline suites shared by CI and local checks. Other scripts can use live services or local data."""
import unittest


def migrations():
    return unittest.defaultTestLoader.loadTestsFromNames([
        "test.test_access_and_schedule.MigrationTests",
        "test.test_run_history.HistoryMigration",
        "test.test_recovery.RecoveryMigration",
        "test.test_chat_turns.ChatMigration",
        "test.test_workspace_pages.PageMigration",
        "test.test_automation.AutomationMigration",
        "test.test_onboarding.CodeMigration",
        "test.test_teams.Migration",
    ])


def regression():
    return unittest.defaultTestLoader.loadTestsFromNames([
        "test.test_access_and_schedule.WorkspaceTests",
        "test.test_run_history.RunHistory",
        "test.test_workspace_pages.WorkspacePages",
        "test.test_recovery.Recovery",
        "test.test_run_outcomes",
        "test.test_output_isolation",
        "test.test_agent_stream",
        "test.test_chat_turns.ChatTurns",
        "test.test_automation.Automation",
        "test.test_onboarding.FirstRun",
        "test.test_onboarding.Accounts",
        "test.test_security.AccountSecurity",
        "test.test_teams.Teams",
        "test.test_model_runtime_cli",
        "test.test_model_imports",
        "test.test_core_policy",
        "test.test_connections",
        "test.test_gmail",
        "test.test_drive",
        "test.test_notion",
        "test.test_calendar",
        "test.test_github",
        "test.test_work_sources",
        "test.test_briefing",
        "test.test_preview",
        "test.test_document_search",
        "test.test_pdf_search",
        "test.test_retrieval",
    ])
