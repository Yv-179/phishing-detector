/**
 * Gmail add-on: scan the open email with the Phishing Detector on AWS.
 *
 * Nothing is sent until the user clicks "Scan this email".
 * The script property API_URL holds the address of the API (terraform output gmail_api_url).
 */

const MAX_EMAIL_BYTES = 4 * 1024 * 1024; // Lambda accepts requests up to 6 MB, after encoding

/** Runs when an email is opened. Shows the button and reads nothing. */
function onMessageOpen() {
  return CardService.newCardBuilder()
    .addSection(CardService.newCardSection()
      .addWidget(text('Check this email for signs of phishing. Its full content is sent to your Phishing Detector and is not saved there.'))
      .addWidget(button('Scan this email')))
    .build();
}

/** Runs when the user clicks the button. */
function scanMessage(event) {
  try {
    return show(reportCard(scan(event)));
  } catch (error) {
    console.error(error);
    return show(errorCard(error.message));
  }
}

function scan(event) {
  const url = PropertiesService.getScriptProperties().getProperty('API_URL');
  if (!url) throw new Error('The script property API_URL is missing.');

  // Temporary access to the open email only
  GmailApp.setCurrentMessageAccessToken(event.gmail.accessToken);
  const raw = GmailApp.getMessageById(event.gmail.messageId).getRawContent();
  const bytes = Utilities.newBlob(raw).getBytes();
  if (bytes.length > MAX_EMAIL_BYTES) throw new Error('This email is larger than 4 MB.');

  const response = UrlFetchApp.fetch(url, {
    method: 'post',
    contentType: 'message/rfc822',
    payload: bytes,
    // Google signs this token. API Gateway checks the signature, so there is no shared password.
    headers: {Authorization: 'Bearer ' + ScriptApp.getIdentityToken()},
    muteHttpExceptions: true,
  });

  const status = response.getResponseCode();
  if (status !== 200) {
    console.error('Scan failed with status ' + status);
    throw new Error(status === 401 ? 'The server did not accept this add-on.' : 'The scan failed (' + status + '). Try again.');
  }
  return JSON.parse(response.getContentText());
}

function reportCard(report) {
  const colors = {phishing: '#b42318', suspicious: '#92580a', clean: '#1c7043'};
  const card = CardService.newCardBuilder()
    .addSection(CardService.newCardSection()
      .addWidget(text('<b><font color="' + (colors[report.verdict] || '#17202b') + '">' + escape(report.title) + '</font></b>'))
      .addWidget(text('<b>' + Number(report.score) + '</b> of 100 risk score'))
      .addWidget(text(escape(report.advice))));

  report.categories.forEach(category => {
    const section = CardService.newCardSection()
      .setHeader(escape(category.title) + ': ' + Number(category.points) + ' of ' + Number(category.maximum) + ' points');
    category.indicators.forEach(item => {
      section.addWidget(CardService.newDecoratedText()
        .setText(escape(item.label))
        .setBottomLabel(item.details.map(disarm).join(', '))
        .setWrapText(true));
    });
    card.addSection(section);
  });
  return card.build();
}

function errorCard(message) {
  return CardService.newCardBuilder()
    .addSection(CardService.newCardSection()
      .addWidget(text('<b>The email was not scanned</b>'))
      .addWidget(text(escape(message)))
      .addWidget(button('Try again')))
    .build();
}

function show(card) {
  return CardService.newActionResponseBuilder()
    .setNavigation(CardService.newNavigation().updateCard(card))
    .build();
}

function text(html) {
  return CardService.newTextParagraph().setText(html);
}

function button(label) {
  return CardService.newTextButton()
    .setText(label)
    .setTextButtonStyle(CardService.TextButtonStyle.FILLED)
    .setOnClickAction(CardService.newAction().setFunctionName('scanMessage'));
}

/** The details come from the scanned email, so they must never become formatting. */
function escape(value) {
  return String(value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/** Also break links, so nobody can click a phishing link inside the report. */
function disarm(value) {
  return escape(value).replace(/http/gi, 'hxxp').replace(/\./g, '[.]');
}

/** Run once from the editor. Prints the value for gmail_addon_audience in Terraform. */
function printAudience() {
  const payload = ScriptApp.getIdentityToken().split('.')[1];
  const claims = JSON.parse(Utilities.newBlob(Utilities.base64DecodeWebSafe(payload)).getDataAsString());
  console.log('issuer: ' + claims.iss);
  console.log('gmail_addon_audience = "' + claims.aud + '"');
}
