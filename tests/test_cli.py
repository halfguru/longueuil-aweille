from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

from typer.testing import CliRunner

from longueuil_aweille.__main__ import app
from longueuil_aweille.status import RegistrationStatus
from longueuil_aweille.verify import VerificationStatus

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


class TestVersion:
    def test_version_flag(self):
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "longueuil-aweille version" in result.stdout


class TestRegister:
    def test_register_missing_config(self, tmp_path: Path):
        result = runner.invoke(app, ["register", "--config", str(tmp_path / "missing.toml")])
        assert result.exit_code != 0

    def test_register_no_participants(self, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text('headless = true\nactivity_name = "Test"\n')
        result = runner.invoke(app, ["register", "--config", str(config)])
        assert result.exit_code == 1
        assert "No participants configured" in result.stdout

    def test_register_invalid_toml(self, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("headless = [unclosed")
        result = runner.invoke(app, ["register", "--config", str(config)])
        assert result.exit_code == 1
        assert "Invalid TOML" in result.stdout
        assert "Traceback" not in result.stdout

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_invalid_config_values(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "123"
telephone = "5145551234"
age = 30
""")
        result = runner.invoke(app, ["register", "--config", str(config), "--no-verify"])

        assert result.exit_code == 1
        assert "Invalid configuration" in result.stdout
        assert "carte_acces" in result.stdout
        assert "14 digits" in result.stdout
        mock_reg_bot.assert_not_called()

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_dry_run_option_and_config(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "01234567890123"
telephone = "5145551234"
age = 30
""")
        mock_reg_instance = MagicMock()
        mock_reg_instance.run = AsyncMock(return_value=RegistrationStatus.DRY_RUN)
        mock_reg_bot.return_value = mock_reg_instance

        result = runner.invoke(
            app, ["register", "--config", str(config), "--dry-run", "--no-verify"]
        )
        assert result.exit_code == 0
        assert "Dry run complete" in result.stdout
        assert mock_reg_bot.call_args[0][0].dry_run is True

        config_with_dry_run = tmp_path / "config_dry_run.toml"
        config_with_dry_run.write_text(
            config.read_text().replace("headless = true", "headless = true\ndry_run = true")
        )
        result = runner.invoke(
            app, ["register", "--config", str(config_with_dry_run), "--no-verify"]
        )
        assert result.exit_code == 0
        assert mock_reg_bot.call_args[0][0].dry_run is True

        result = runner.invoke(
            app,
            ["register", "--config", str(config_with_dry_run), "--no-dry-run", "--no-verify"],
        )
        assert result.exit_code == 0
        assert mock_reg_bot.call_args[0][0].dry_run is False

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_success(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "01234567890123"
telephone = "5145551234"
age = 30
""")

        mock_reg_instance = MagicMock()
        mock_reg_instance.run = AsyncMock(return_value=RegistrationStatus.SUCCESS)
        mock_reg_bot.return_value = mock_reg_instance

        result = runner.invoke(app, ["register", "--config", str(config), "--no-verify"])

        assert result.exit_code == 0
        assert "Registration completed" in result.stdout

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_timeout(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "01234567890123"
telephone = "5145551234"
age = 30
""")

        mock_reg_instance = MagicMock()
        mock_reg_instance.run = AsyncMock(return_value=RegistrationStatus.TIMEOUT)
        mock_reg_bot.return_value = mock_reg_instance

        result = runner.invoke(app, ["register", "--config", str(config), "--no-verify"])

        assert result.exit_code == 1
        assert "timed out" in result.stdout.lower()

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_timeout_with_cli_option(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
timeout = 600
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "01234567890123"
telephone = "5145551234"
age = 30
""")

        mock_reg_instance = MagicMock()
        mock_reg_instance.run = AsyncMock(return_value=RegistrationStatus.TIMEOUT)
        mock_reg_bot.return_value = mock_reg_instance

        result = runner.invoke(
            app, ["register", "--config", str(config), "--timeout", "30", "--no-verify"]
        )

        assert result.exit_code == 1
        settings_arg = mock_reg_bot.call_args[0][0]
        assert settings_arg.timeout == 30

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_no_wait_option(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "01234567890123"
telephone = "5145551234"
age = 30
""")

        mock_reg_instance = MagicMock()
        mock_reg_instance.run = AsyncMock(return_value=RegistrationStatus.NOT_YET_OPEN)
        mock_reg_instance.registration_window = None
        mock_reg_bot.return_value = mock_reg_instance

        result = runner.invoke(
            app, ["register", "--config", str(config), "--no-wait", "--no-verify"]
        )

        assert result.exit_code == 1
        settings_arg = mock_reg_bot.call_args[0][0]
        assert settings_arg.wait_until_open is False

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_waitlist_option(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "01234567890123"
telephone = "5145551234"
age = 30
""")

        mock_reg_instance = MagicMock()
        mock_reg_instance.run = AsyncMock(return_value=RegistrationStatus.SUCCESS)
        mock_reg_bot.return_value = mock_reg_instance

        # Without a CLI flag, the config file value (default false) is respected
        result = runner.invoke(app, ["register", "--config", str(config), "--no-verify"])
        assert result.exit_code == 0
        settings_arg = mock_reg_bot.call_args[0][0]
        assert settings_arg.waitlist is False

        # Explicit --waitlist enables it
        result = runner.invoke(
            app, ["register", "--config", str(config), "--waitlist", "--no-verify"]
        )
        assert result.exit_code == 0
        settings_arg = mock_reg_bot.call_args[0][0]
        assert settings_arg.waitlist is True

        # Config waitlist = true is respected when no flag is passed
        config_with_waitlist = tmp_path / "config_waitlist.toml"
        config_with_waitlist.write_text(
            config.read_text().replace("headless = true", "headless = true\nwaitlist = true")
        )
        result = runner.invoke(
            app, ["register", "--config", str(config_with_waitlist), "--no-verify"]
        )
        assert result.exit_code == 0
        settings_arg = mock_reg_bot.call_args[0][0]
        assert settings_arg.waitlist is True

        # Explicit --no-waitlist overrides config waitlist = true
        result = runner.invoke(
            app,
            [
                "register",
                "--config",
                str(config_with_waitlist),
                "--no-waitlist",
                "--no-verify",
            ],
        )
        assert result.exit_code == 0
        settings_arg = mock_reg_bot.call_args[0][0]
        assert settings_arg.waitlist is False

    @patch("longueuil_aweille.__main__.RegistrationBot")
    def test_register_keyboard_interrupt(self, mock_reg_bot, tmp_path: Path):
        config = tmp_path / "config.toml"
        config.write_text("""
headless = true
activity_name = "Test Activity"

[[participants]]
name = "Test User"
carte_acces = "01234567890123"
telephone = "5145551234"
age = 30
""")

        mock_reg_instance = MagicMock()
        mock_reg_instance.run = AsyncMock(side_effect=KeyboardInterrupt)
        mock_reg_bot.return_value = mock_reg_instance

        result = runner.invoke(app, ["register", "--config", str(config), "--no-verify"])

        assert result.exit_code == 0
        assert "cancelled by user" in result.stdout.lower()


class TestVerify:
    @patch("longueuil_aweille.__main__.VerificationBot")
    def test_verify_valid(self, mock_bot):
        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(return_value=VerificationStatus.VALID)
        mock_bot.return_value = mock_instance

        result = runner.invoke(app, ["verify", "--carte", "01234567890123", "--tel", "5145551234"])

        assert result.exit_code == 0
        assert "valid" in result.stdout.lower()

    @patch("longueuil_aweille.__main__.VerificationBot")
    def test_verify_invalid(self, mock_bot):
        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(return_value=VerificationStatus.INVALID)
        mock_bot.return_value = mock_instance

        result = runner.invoke(app, ["verify", "--carte", "01234567890123", "--tel", "5145551234"])

        assert result.exit_code == 1
        assert "invalid" in result.stdout.lower()

    def test_verify_missing_args(self):
        result = runner.invoke(app, ["verify"])
        assert result.exit_code != 0


class TestBrowse:
    @patch("longueuil_aweille.__main__.ActivityScraper")
    def test_browse_no_activities(self, mock_scraper):
        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(return_value=[])
        mock_scraper.return_value = mock_instance

        result = runner.invoke(app, ["browse", "--headless"])

        assert result.exit_code == 0
        assert "No activities found" in result.stdout

    @patch("longueuil_aweille.__main__.ActivityScraper")
    def test_browse_with_activities(self, mock_scraper):
        from longueuil_aweille.browse import Activity
        from longueuil_aweille.status import ActivityStatus

        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(
            return_value=[
                Activity(
                    name="Test Activity",
                    code="ABC123",
                    domain="Test Domain",
                    age_min=5,
                    age_max=12,
                    start_date="1 janvier 2025",
                    end_date="31 mars 2025",
                    promoter="Test Promoter",
                    spots=10,
                    price="50$",
                    days="Lundi",
                    times="18:00-19:00",
                    location="Test Location",
                    status=ActivityStatus.AVAILABLE,
                )
            ]
        )
        mock_instance.filter_activities.return_value = mock_instance.run.return_value
        mock_scraper.return_value = mock_instance

        result = runner.invoke(app, ["browse", "--headless"])

        assert result.exit_code == 0
        assert "Test Activity" in result.stdout
        assert "1 found" in result.stdout

    @patch("longueuil_aweille.__main__.ActivityScraper")
    def test_browse_scrape_error(self, mock_scraper):
        from longueuil_aweille.browse import ScrapeError

        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(side_effect=ScrapeError("Scraping failed: boom"))
        mock_scraper.return_value = mock_instance

        result = runner.invoke(app, ["browse", "--headless"])

        assert result.exit_code == 1
        assert "Scraping failed: boom" in result.stdout
        assert "No activities found" not in result.stdout

    @patch("longueuil_aweille.__main__.ActivityScraper")
    def test_browse_domain_not_found(self, mock_scraper):
        from longueuil_aweille.browse import DomainNotFoundError

        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(
            side_effect=DomainNotFoundError("Bad Domain", ["Domain A", "Domain B"])
        )
        mock_scraper.return_value = mock_instance

        result = runner.invoke(app, ["browse", "--domain", "Bad Domain", "--headless"])

        assert result.exit_code == 1
        assert "not found" in result.stdout.lower()
        assert "Domain A" in result.stdout
