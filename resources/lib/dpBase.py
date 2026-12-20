# -*- coding: utf-8 -*-
"""
Common base of the data providers

SPDX-License-Identifier: MIT
"""
import json
from ckfw.webResource import WebResource


class DpBase(object):
    """
    Loading and mapping shared by DpTagesschau and DpZdfHeute
    """

    def __init__(self, pAddon, pTopic):
        """
        Args:
            pAddon(Kodi): the addon

            pTopic(str): topic of the logger
        """
        self.addon = pAddon
        self.logger = self.addon.createLogger(pTopic)

    def _loadText(self, pUrl, pHeader=None):
        """
        Downloads an url as text (utf-8)

        Raises:
            Exception: network errors, abort
        """
        return WebResource(self.addon, pUrl, pHeader).retrieveAsString().decode('utf-8')

    def _loadJson(self, pUrl, pHeader=None):
        """
        Downloads an url and parses the json (dict or list)

        Raises:
            ValueError: no json; Exception: network errors, abort
        """
        return json.loads(self._loadText(pUrl, pHeader))

    def _mapEntries(self, pEntries, pMapper):
        """
        Maps each entry with pMapper. An entry that is no dict, for which the mapper raises
        or returns None is skipped (one broken entry does not cost the whole list).

        Args:
            pEntries(list): entries of the api, None for none

            pMapper(function): entry (dict) -> Params or None

        Returns:
            list: the mapped entries
        """
        result = []
        for entry in pEntries or []:
            if not isinstance(entry, dict):
                continue
            try:
                model = pMapper(entry)
            except (AttributeError, IndexError, KeyError, TypeError, ValueError) as err:
                self.logger.warning('skipped entry {}: {!r}', entry.get('title'), err)
                continue
            if model is not None:
                result.append(model)
        return result
