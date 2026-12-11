// Google Apps Script relay for Wildberries card.wb.ru
// 1) script.google.com -> New project -> paste this file
// 2) Set RELAY_KEY below (or leave empty)
// 3) Deploy -> New deployment -> Web app
//    Execute as: Me, Who has access: Anyone
// 4) Copy the /exec URL and add it as WB_RELAY_URL in GitHub

var RELAY_KEY = "";

function doGet(e) {
  var url = e.parameter.url;
  var key = e.parameter.key;

  if (RELAY_KEY && key !== RELAY_KEY) {
    return ContentService.createTextOutput('forbidden');
  }
  if (!url || !/^https:\/\/(card|u-card)\.wb\.ru\/cards\//.test(url)) {
    return ContentService.createTextOutput('bad target');
  }

  var resp = UrlFetchApp.fetch(url, {
    muteHttpExceptions: true,
    headers: {
      'User-Agent':
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
        '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
      Accept: 'application/json, text/plain, */*',
      'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
      Origin: 'https://www.wildberries.ru',
      Referer: 'https://www.wildberries.ru/',
    },
  });

  return ContentService.createTextOutput(resp.getContentText()).setMimeType(
    ContentService.MimeType.JSON
  );
}
