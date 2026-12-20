# -*- coding: utf-8 -*-
"""
Data provider for Tagesschau (ARD)

SPDX-License-Identifier: MIT
"""

# pylint: disable=line-too-long
import json
import re
import datetime
from ckfw import utils as pyUtils
from .dpBase import DpBase

try:
    from html import unescape  # Python 3
except ImportError:  # Python 2
    from HTMLParser import HTMLParser
    unescape = HTMLParser().unescape


class DpTagesschau(DpBase):
    """
    Videos of tagesschau.de: channels (top list), news (ARD folder) and the archive per day
    """

    CHANNEL = 'ARD'
    URL_CHANNELS = 'https://www.tagesschau.de/api2u/channels'
    URL_NEWS = 'https://www.tagesschau.de/api2u/news'
    URL_ARCHIVE = 'https://www.tagesschau.de/archiv/sendungen?datum={}'
    # json of the archive page in data-v attributes; [^"]* stays inside the attribute
    ARCHIVE_DATA = re.compile(r'data-v\s*=\s*"([^"]*)"')
    # broadcastedOnDateTime, e.g. 2026-12-19T19:00:00+0000
    ARCHIVE_TIME = '%Y-%m-%dT%H:%M:%S%z'
    IMAGE_VARIANT = '16x9-512'

    def __init__(self, pAddon):
        """
        Args:
            pAddon(Kodi): the addon
        """
        super(DpTagesschau, self).__init__(pAddon, 'DpTagesschau')

    def loadData(self):
        """
        Videos of the top list (channels: tagesschau, tagesthemen, livestream, ...)

        Returns:
            list: Params, entries without video are skipped

        Raises:
            Exception: network errors, no json
        """
        self.logger.debug('loadData')
        data = self._loadJson(self.URL_CHANNELS)
        return self._mapEntries(data.get('channels'), self._channelToModel)

    def _channelToModel(self, pChannel):
        """ Entry of the top list from a channel, None without video """
        url = self._extractVideo(pChannel)
        if not url:
            return None
        title = pChannel.get('title')
        if title is None:  # sometimes the title is empty
            title = self._extractTrackingTitle(pChannel)
        dataModel = self._newModel(pChannel.get('sophoraId'), title, self._extractDate(pChannel),
                                   self._extractImage(pChannel), url)
        dataModel.mode = 'play'
        #
        # current broadcast: air date from its start (epoch seconds)
        startTime = pChannel.get('start')
        if startTime and title.startswith('Aktuelle Sendung'):
            self.logger.debug('Aktuelle Sendung {} start {}', title, startTime)
            dataModel.aired = datetime.datetime.fromtimestamp(startTime).strftime('%Y-%m-%d %H:%M:%S')
        #
        # without air date it is a livestream: its tracking length (24 h) is no duration
        dataModel.duration = self._extractDuration(pChannel) if dataModel.aired else None
        return dataModel

    def loadShows(self):
        """
        Videos of the news (ARD folder)

        Returns:
            list: Params, other types and entries without video are skipped

        Raises:
            Exception: network errors, no json
        """
        self.logger.debug('loadShows')
        data = self._loadJson(self.URL_NEWS)
        return self._mapEntries(data.get('news'), self._newsToModel)

    def _newsToModel(self, pEntry):
        """ Video of the news, None for other types or without video """
        if pEntry.get('type') != 'video':
            return None
        url = self._extractVideo(pEntry)
        if not url:
            return None
        dataModel = self._newModel(pEntry.get('sophoraId'), pEntry.get('title'), self._extractDate(pEntry),
                                   self._extractImage(pEntry), url)
        dataModel.duration = self._extractDuration(pEntry)
        return dataModel

    def loadArchive(self, pDate):
        """
        Broadcasts of a day from the archive page; a past day is cached for CACHE_FINAL

        Args:
            pDate(str): day 'YYYY-MM-DD'

        Returns:
            list: Params (aired in epoch seconds), entries without video are skipped

        Raises:
            Exception: network errors
        """
        self.logger.debug('loadArchive {}', pDate)
        age = self.CACHE_FINAL if pDate and pDate < datetime.date.today().isoformat() else self.CACHE_LIST
        page = self._loadText(self.URL_ARCHIVE.format(pDate), pAge=age)
        return self._mapEntries(self._archiveMediaCollections(page), self._archiveToModel)

    def _archiveMediaCollections(self, pPage):
        """ The media collections (mc) in the data-v attributes of the archive page """
        result = []
        for raw in self.ARCHIVE_DATA.findall(pPage):
            try:
                data = json.loads(unescape(raw))
            except ValueError:
                continue  # no json
            if isinstance(data, dict) and isinstance(data.get('mc'), dict):
                result.append(data.get('mc'))
        return result

    def _archiveToModel(self, pMc):
        """ Entry of the archive from a media collection, None without video """
        url = pyUtils.extractJsonValue(pMc, 'streams', 0, 'media', -1, 'url')
        if not url:
            return None
        meta = pMc.get('meta') or {}
        image = pyUtils.extractJsonValue(meta, 'images', 0, 'url')
        image = image.replace('{size}', '1x1-small').replace('{width}', '512') if image else ''
        dataModel = self._newModel(meta.get('title'), meta.get('title'), self._epoch(meta.get('broadcastedOnDateTime')),
                                   image, url)
        dataModel.duration = pyUtils.extractJsonValue(pMc, 'pluginData', 'trackingAgf@all', 'clipData', 'length')
        return dataModel

    def _epoch(self, pTimestamp):
        """ Epoch seconds of a time with offset ('+0000', '+01:00', 'Z'), None if missing or invalid """
        if not pTimestamp:
            return None
        try:
            return pyUtils.epoch_from_timestamp(pTimestamp, self.ARCHIVE_TIME)
        except ValueError:
            self.logger.debug('invalid time {}', pTimestamp)
            return None

    def _extractDate(self, pElement):
        """ date as local time 'YYYY-MM-DD HH:MM:SS', None without """
        return self._localTime(pElement.get('date'))

    def _extractImage(self, pElement):
        """ Image url (variant IMAGE_VARIANT, else the last one), '' without """
        return self._pickImage(pyUtils.extractJsonValue(pElement, 'teaserImage', 'imageVariants'), self.IMAGE_VARIANT)

    def _extractVideo(self, pElement):
        """ Url of the adaptive stream, '' without """
        return pyUtils.extractJsonValue(pElement, 'streams', 'adaptivestreaming') or ''

    def _extractTrackingTitle(self, pElement):
        """ Title of the tracking data (second entry), 'UNK' without """
        title = pyUtils.extractJsonValue(pElement, 'tracking', 1, 'title')
        return 'UNK' if title is None else title

    def _extractDuration(self, pElement):
        """
        Length of the tracking data (second entry) in seconds, 0 without

        Raises:
            ValueError: length is no number (the entry is skipped)
        """
        length = pyUtils.extractJsonValue(pElement, 'tracking', 1, 'length')
        return 0 if length is None else int(length)
