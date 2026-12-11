import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ReleaseWorkflowTests(unittest.TestCase):
    def test_version_is_semantic(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^[0-9]+\.[0-9]+\.[0-9]+$")

    def test_main_publishes_latest_and_version_while_staging_is_moving(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        main_block = workflow.split("main)", 1)[1].split(";;", 1)[0]
        staging_block = workflow.split("staging)", 1)[1].split(";;", 1)[0]

        self.assertIn("${DOCKER_IMAGE_NAME}:latest", main_block)
        self.assertIn("${DOCKER_IMAGE_NAME}:${release_version}", main_block)
        self.assertEqual(
            re.findall(r"\$\{DOCKER_IMAGE_NAME\}:[^\s\"]+", staging_block), ["${DOCKER_IMAGE_NAME}:staging"]
        )
        self.assertIn("VERSION must be increased before merging to main", workflow)
        self.assertNotIn("DOCKER_IMAGE_TAG_STAGING", workflow)

    def test_documentation_only_changes_skip_image_release(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

        self.assertIn("id: docker-image-changes", workflow)
        self.assertIn("Dockerfile|.dockerignore|VERSION|config/*|dashboard/*|scripts/*", workflow)
        self.assertIn("steps.docker-image-changes.outputs.changed == 'true'", workflow)
        self.assertIn("needs.check.outputs.docker_image_changed == 'true'", workflow)

    def test_stock_staging_tag_publishes_only_its_version_with_the_fix_disabled(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        block = workflow.split("v*-staging-stock.*)", 1)[1].split(";;", 1)[0]
        self.assertIn('tags="${DOCKER_IMAGE_NAME}:${GITHUB_REF_NAME#v}"', block)
        self.assertNotIn(":latest", block)
        self.assertNotIn(":staging", block)
        self.assertIn("traffic_fix=false", block)
        self.assertIn("build-args: TRAFFIC_FIX_DEFAULT=${{ steps.docker-image-tags.outputs.traffic_fix }}", workflow)
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("ARG TRAFFIC_FIX_DEFAULT=true", dockerfile)
        self.assertIn("ENV ACEVO_TRAFFIC_CRASH_FIX=${TRAFFIC_FIX_DEFAULT}", dockerfile)

    def test_compose_files_keep_the_simple_latest_default(self):
        expected = "image: zino1337/acevo-server:latest"
        for name in ("docker-compose.yml", "docker-compose-race.yml", "docker-compose.winvol.yml"):
            with self.subTest(name=name):
                self.assertIn(expected, (ROOT / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
