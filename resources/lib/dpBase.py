# -*- coding: utf-8 -*-
"""
Common base of the data providers

Answers of the apis are kept in a file cache (<profile>/cache): lists for
CACHE_LIST seconds, so going back in Kodi does not load them again.

SPDX-License-Identifier: MIT
"""
from ckfw import utils as pyUtils
from ckfw.cache import Cache
from ckfw.params import Params
from ckfw.webResource import WebResource


class DpBase(object):
    """
    Loading (with cache) and mapping shared by DpTagesschau and DpZdfHeute
    """

    CACHE_DIR = 'cache'
    # lifetime of a cached list in seconds
    CACHE_LIST = 5 * 60
    # lifetime of an answer that does not change any more (archive of a past day)
    CACHE_FINAL = 24 * 3600
    # name of the channel in the entries (set by the subclass)
    CHANNEL = None

    def __init__(self, pAddon, pTopic):
        """
        Args:
            pAddon(Kodi): the addon

            pTopic(str): topic of the logger
        """
        self.addon = pAddon
        self.logger = self.addon.createLogger(pTopic)
        # the longest lifetime as default: the daily cleanup keeps archive days
        self.cache = Cache(cacheTime=self.CACHE_FINAL, subdir=self.CACHE_DIR, baseDir=pAddon.getAddonDataPath())

    def _loadText(self, pUrl, pHeader=None, pAge=CACHE_LIST):
        """
        Downloads an url as text (utf-8), from the cache if it is younger than pAge

        Args:
            pUrl(str): the url

            pHeader(dict, optional): http headers

            pAge(int): maximum age of a cached answer in seconds; 0 loads always and caches nothing

        Returns:
            str: the text

        Raises:
            Exception: network errors, abort (nothing is cached)
        """
        if pAge > 0:
            text = self.cache.get(pUrl, pAge)
            if text is not None:
                self.logger.debug('from cache {}', pUrl)
                return text
        text = WebResource(self.addon, pUrl, pHeader).retrieveAsString().decode('utf-8')
        if pAge > 0:
            self.cache.set(pUrl, text)
        return text

    def _loadJson(self, pUrl, pHeader=None, pAge=CACHE_LIST):
        """
        Downloads an url and parses the json; arguments as _loadText

        Returns:
            dict or list: the json, objects in the order of the api (also in Python 2)

        Raises:
            ValueError: no json; Exception: network errors, abort
        """
        return pyUtils.json_loads(self._loadText(pUrl, pHeader, pAge))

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

    def _newModel(self, pId, pTitle, pAired, pImage, pUrl):
        """
        An entry of a list for KodiUI

        Args:
            pId(str): id of the entry

            pTitle(str): title

            pAired(str or int): air date as local time 'YYYY-MM-DD HH:MM:SS' or epoch seconds, None without

            pImage(str): image url, '' without

            pUrl(str): video or folder url

        Returns:
            Params: the entry with channel CHANNEL
        """
        dataModel = Params()
        dataModel.channel = self.CHANNEL
        dataModel.id = pId
        dataModel.title = pTitle
        dataModel.aired = pAired
        dataModel.image = pImage
        dataModel.url = pUrl
        return dataModel

    @staticmethod
    def _pickImage(pVariants, pPreferred):
        """
        Image url from the variants of an image

        Args:
            pVariants(dict): variant name -> url (anything else counts as none)

            pPreferred(str): name of the wanted variant

        Returns:
            str: the preferred variant, else the last one, '' without
        """
        if not isinstance(pVariants, dict) or not pVariants:
            return ''
        if pVariants.get(pPreferred) is not None:
            return pVariants.get(pPreferred)
        return list(pVariants.values())[-1]

    @staticmethod
    def _localTime(pValue):
        """ Time 'YYYY-MM-DDTHH:MM:SS...' of the api as 'YYYY-MM-DD HH:MM:SS' (offset dropped), None without """
        return pValue[0:19].replace('T', ' ') if pValue else None
