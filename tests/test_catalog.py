import unittest
from unittest.mock import patch

from agentpilot.catalog import search_catalog


class CatalogTests(unittest.TestCase):
    def test_search_uses_public_repository_ids_and_keeps_sizes_separate(self):
        def fetch(url):
            if '/api/models?' in url:
                return [{'id': 'owner/model', 'private': False, 'tags': ['license:apache-2.0'], 'pipeline_tag': 'text-generation'},
                        {'id': '../unsafe', 'private': False}, {'id': 'owner/private', 'private': True}]
            self.assertEqual(url, 'https://huggingface.co/api/models/owner/model')
            return {'usedStorage': 123456}
        with patch('agentpilot.catalog.fetch_json', side_effect=fetch):
            self.assertEqual(search_catalog('model'), [{'id': 'owner/model', 'license': 'apache-2.0', 'pipeline': 'text-generation', 'storage_bytes': 123456}])

    def test_invalid_search_is_rejected_before_network(self):
        with patch('agentpilot.catalog.fetch_json') as fetch:
            for query in ['', ' ' * 3, 'a' * 81]:
                with self.assertRaises(ValueError):
                    search_catalog(query)
            fetch.assert_not_called()
