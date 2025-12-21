"""Tests for project management functionality."""

import pytest
from datetime import date


class TestProjectDatabase:
    """Test project database operations."""

    @pytest.mark.asyncio
    async def test_add_project(self, test_db):
        """Test adding a new project."""
        # Add a user first
        user_id = await test_db.add_user(123456789, "testuser")

        # Add a project
        project_id = await test_db.add_project(
            user_id=user_id,
            name="Test Project",
            description="A test project",
            priority=7,
            estimated_hours=10.0
        )

        assert project_id is not None
        assert project_id > 0

    @pytest.mark.asyncio
    async def test_get_project_by_name(self, test_db):
        """Test retrieving a project by name."""
        user_id = await test_db.add_user(123456790, "testuser2")

        await test_db.add_project(
            user_id=user_id,
            name="My Project",
            description="Description here",
            priority=5
        )

        project = await test_db.get_project_by_name(user_id, "My Project")

        assert project is not None
        assert project["name"] == "My Project"
        assert project["description"] == "Description here"
        assert project["priority"] == 5
        assert project["status"] == "active"

    @pytest.mark.asyncio
    async def test_get_user_projects(self, test_db):
        """Test retrieving all projects for a user."""
        user_id = await test_db.add_user(123456791, "testuser3")

        await test_db.add_project(user_id=user_id, name="Project A", priority=8)
        await test_db.add_project(user_id=user_id, name="Project B", priority=5)
        await test_db.add_project(user_id=user_id, name="Project C", priority=10)

        projects = await test_db.get_user_projects(user_id)

        assert len(projects) == 3
        # Should be ordered by priority DESC
        assert projects[0]["name"] == "Project C"
        assert projects[1]["name"] == "Project A"
        assert projects[2]["name"] == "Project B"

    @pytest.mark.asyncio
    async def test_update_project(self, test_db):
        """Test updating a project."""
        user_id = await test_db.add_user(123456792, "testuser4")

        project_id = await test_db.add_project(
            user_id=user_id,
            name="Update Test",
            priority=5
        )

        # Update multiple fields
        result = await test_db.update_project(
            project_id,
            status="paused",
            priority=9,
            progress_percentage=50.0
        )

        assert result is True

        project = await test_db.get_project(project_id)
        assert project["status"] == "paused"
        assert project["priority"] == 9
        assert project["progress_percentage"] == 50.0

    @pytest.mark.asyncio
    async def test_delete_project(self, test_db):
        """Test deleting a project."""
        user_id = await test_db.add_user(123456793, "testuser5")

        project_id = await test_db.add_project(
            user_id=user_id,
            name="To Delete"
        )

        # Delete the project
        result = await test_db.delete_project(project_id)
        assert result is True

        # Verify it's gone
        project = await test_db.get_project(project_id)
        assert project is None

    @pytest.mark.asyncio
    async def test_log_project_session(self, test_db):
        """Test logging a work session on a project."""
        user_id = await test_db.add_user(123456794, "testuser6")

        project_id = await test_db.add_project(
            user_id=user_id,
            name="Session Test"
        )

        # Log a session
        session_id = await test_db.log_project_session(
            project_id=project_id,
            user_id=user_id,
            duration_minutes=30,
            notes="Worked on feature X"
        )

        assert session_id is not None

        # Verify time was added to project
        project = await test_db.get_project(project_id)
        assert project["time_invested_minutes"] == 30

        # Log another session
        await test_db.log_project_session(
            project_id=project_id,
            user_id=user_id,
            duration_minutes=45
        )

        project = await test_db.get_project(project_id)
        assert project["time_invested_minutes"] == 75

    @pytest.mark.asyncio
    async def test_get_project_sessions(self, test_db):
        """Test retrieving project sessions."""
        user_id = await test_db.add_user(123456795, "testuser7")

        project_id = await test_db.add_project(
            user_id=user_id,
            name="Sessions Test"
        )

        # Log multiple sessions
        await test_db.log_project_session(project_id, user_id, 30, "Session 1")
        await test_db.log_project_session(project_id, user_id, 45, "Session 2")
        await test_db.log_project_session(project_id, user_id, 60, "Session 3")

        sessions = await test_db.get_project_sessions(project_id)

        assert len(sessions) == 3
        # Should be ordered by session_date DESC
        assert sessions[0]["duration_minutes"] == 60
        assert sessions[0]["notes"] == "Session 3"

    @pytest.mark.asyncio
    async def test_get_user_project_stats(self, test_db):
        """Test retrieving aggregated project statistics."""
        user_id = await test_db.add_user(123456796, "testuser8")

        # Add projects with different statuses
        project_id1 = await test_db.add_project(user_id, "Active 1")
        project_id2 = await test_db.add_project(user_id, "Active 2")
        project_id3 = await test_db.add_project(user_id, "Completed")
        await test_db.update_project(project_id3, status="completed")

        # Log time on projects
        await test_db.log_project_session(project_id1, user_id, 60)
        await test_db.log_project_session(project_id2, user_id, 90)

        stats = await test_db.get_user_project_stats(user_id)

        assert stats["status_counts"]["active"] == 2
        assert stats["status_counts"]["completed"] == 1
        assert stats["total_minutes"] == 150
        assert stats["total_hours"] == 2.5
        assert len(stats["time_by_project"]) == 2

    @pytest.mark.asyncio
    async def test_unique_project_names_per_user(self, test_db):
        """Test that project names must be unique per user."""
        import aiosqlite

        user_id = await test_db.add_user(123456797, "testuser9")

        await test_db.add_project(user_id, "Unique Name")

        # Attempt to add duplicate should raise IntegrityError
        with pytest.raises(aiosqlite.IntegrityError):
            await test_db.add_project(user_id, "Unique Name")

    @pytest.mark.asyncio
    async def test_filter_projects_by_status(self, test_db):
        """Test filtering projects by status."""
        user_id = await test_db.add_user(123456798, "testuser10")

        project_id1 = await test_db.add_project(user_id, "Active Project")
        project_id2 = await test_db.add_project(user_id, "Paused Project")
        await test_db.update_project(project_id2, status="paused")

        active_projects = await test_db.get_user_projects(user_id, status="active")
        paused_projects = await test_db.get_user_projects(user_id, status="paused")

        assert len(active_projects) == 1
        assert active_projects[0]["name"] == "Active Project"
        assert len(paused_projects) == 1
        assert paused_projects[0]["name"] == "Paused Project"


class TestDetailedCommits:
    """Test detailed commit operations with multi-prompt scores."""

    @pytest.mark.asyncio
    async def test_add_commit_with_detailed_scores(self, test_db):
        """Test adding a commit with detailed evaluation scores."""
        user_id = await test_db.add_user(123456799, "testuser11")

        commit_id = await test_db.add_commit_with_detailed_scores(
            user_id=user_id,
            content="Worked on the new feature",
            score=0.75,
            evaluation="Good overall progress",
            heart_score=0.80,
            understanding_score=0.70,
            progress_score=0.75,
            heart_evaluation="Showed enthusiasm for the work",
            understanding_evaluation="Demonstrated solid understanding",
            progress_evaluation="Made tangible progress on deliverables",
            project_id=None
        )

        assert commit_id is not None
        assert commit_id > 0

    @pytest.mark.asyncio
    async def test_add_commit_with_project_link(self, test_db):
        """Test adding a commit linked to a project."""
        user_id = await test_db.add_user(123456800, "testuser12")

        project_id = await test_db.add_project(user_id, "Linked Project")

        commit_id = await test_db.add_commit_with_detailed_scores(
            user_id=user_id,
            content="Worked on linked project",
            score=0.80,
            evaluation="Great work on the project",
            heart_score=0.85,
            understanding_score=0.75,
            progress_score=0.80,
            heart_evaluation="Passionate about this project",
            understanding_evaluation="Deep technical understanding",
            progress_evaluation="Significant deliverables completed",
            project_id=project_id
        )

        assert commit_id is not None

    @pytest.mark.asyncio
    async def test_get_detailed_commit_history(self, test_db):
        """Test retrieving detailed commit history."""
        user_id = await test_db.add_user(123456801, "testuser13")

        project_id = await test_db.add_project(user_id, "History Test Project")

        # Add commits with detailed scores
        await test_db.add_commit_with_detailed_scores(
            user_id=user_id,
            content="First commit",
            score=0.70,
            evaluation="Good start",
            heart_score=0.70,
            understanding_score=0.70,
            progress_score=0.70,
            heart_evaluation="",
            understanding_evaluation="",
            progress_evaluation="",
            project_id=project_id
        )

        await test_db.add_commit_with_detailed_scores(
            user_id=user_id,
            content="Second commit",
            score=0.85,
            evaluation="Excellent progress",
            heart_score=0.90,
            understanding_score=0.80,
            progress_score=0.85,
            heart_evaluation="",
            understanding_evaluation="",
            progress_evaluation="",
            project_id=None
        )

        commits = await test_db.get_detailed_commit_history(user_id, days=7)

        assert len(commits) == 2
        # Most recent first
        assert commits[0]["content"] == "Second commit"
        assert commits[0]["heart_score"] == 0.90
        assert commits[0]["project_name"] is None
        assert commits[1]["content"] == "First commit"
        assert commits[1]["project_name"] == "History Test Project"
