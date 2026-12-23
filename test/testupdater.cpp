/*
 * SPDX-FileCopyrightText: 2024 Nextcloud GmbH and Nextcloud contributors
 * SPDX-FileCopyrightText: 2014 ownCloud, Inc.
 * SPDX-License-Identifier: CC0-1.0
 * 
 * This software is in the public domain, furnished "as is", without technical
 * support, and with no warranty, express or implied, as to its usefulness for
 * any purpose.
 */

#include <QtTest>

#include "common/filesystembase.h"
#include "updater/updater.h"
#include "updater/ocupdater.h"
#include "configfile.h"
#include "config.h"
#include "logger.h"
#include "filesystem.h"

using namespace Qt::StringLiterals;

#ifdef HAVE_QHTTPSERVER
#include <QHttpServer>
#include <QTcpServer>
#endif

using namespace OCC;

class TestUpdater : public QObject
{
    Q_OBJECT

private Q_SLOTS:
    void initTestCase()
    {
        OCC::Logger::instance()->setLogFlush(true);
        OCC::Logger::instance()->setLogDebug(true);

        QStandardPaths::setTestModeEnabled(true);
    }

    void testCapForkUpdateEndpoint()
    {
#if CAP_GITHUB_UPDATES
        const auto expected = QUrl(QStringLiteral("https://github.com/capskov/desktop/releases/latest/download/cap-update.xml"));
        QCOMPARE(Updater::updateUrl(), expected);
        QVERIFY(Updater::updateUrl().query().isEmpty());
#else
        QSKIP("CAP update channel is not enabled");
#endif
    }

    void testVersionToInt()
    {
        qint64 lowVersion = Updater::Helper::versionToInt(1,2,80,3000);
        QCOMPARE(Updater::Helper::stringVersionToInt("1.2.80.3000"), lowVersion);

        qint64 highVersion = Updater::Helper::versionToInt(99,2,80,3000);
        qint64 currVersion = Updater::Helper::currentVersionToInt();
        QVERIFY(currVersion > 0);
        QVERIFY(currVersion > lowVersion);
        QVERIFY(currVersion < highVersion);
    }

    void testUpdateCheckGating_data()
    {
        QTest::addColumn<bool>("userInitiated");
        QTest::addColumn<bool>("skipUpdateCheck");
        QTest::addColumn<bool>("autoUpdateCheck");
        QTest::addColumn<bool>("allowed");

        QTest::newRow("skip blocks a user check") << true << true << true << false;
        QTest::newRow("skip blocks a background check") << false << true << true << false;
        QTest::newRow("user check allowed with auto off") << true << false << false << true;
        QTest::newRow("user check allowed with auto on") << true << false << true << true;
        QTest::newRow("background allowed with auto on") << false << false << true << true;
        QTest::newRow("background blocked with auto off") << false << false << false << false;
    }

    void testUpdateCheckGating()
    {
        QFETCH(bool, userInitiated);
        QFETCH(bool, skipUpdateCheck);
        QFETCH(bool, autoUpdateCheck);
        QFETCH(bool, allowed);

        QCOMPARE(Updater::updateCheckAllowed(userInitiated, skipUpdateCheck, autoUpdateCheck), allowed);
    }

    // Reproduces #7009: on the first start of a newly installed version the
    // leftover installer must be gone. Application::configVersionMigration()
    // (src/gui/application.cpp:161-164) drops the Updater/* keys before
    // main() calls handleStartup() (src/gui/main.cpp:104 vs 142), so the
    // cleanup in NSISUpdater::handleStartup() never sees the artifact.
    void testLeftoverInstallerIsRemovedAfterVersionChange()
    {
        QTemporaryDir tempDir;
        QVERIFY(tempDir.isValid());
        QVERIFY(ConfigFile::setConfDir(tempDir.path()));

        ConfigFile cfg;
        const auto writeFile = [](const QString &path, const QByteArray &contents) {
            QFile f(path);
            return f.open(QIODevice::WriteOnly) && f.write(contents) == contents.size();
        };

        // a previous run downloaded an installer and msiexec left its log behind
        const auto installer = FileSystem::joinPath(cfg.configPath(), "Nextcloud-1.0.0-x64.msi"_L1);
        const auto msiLog = FileSystem::joinPath(cfg.configPath(), "msi.log"_L1);
        QVERIFY(writeFile(installer, "this would be the installer"_ba));
        QVERIFY(writeFile(msiLog, "this would be the msiexec log"_ba));

        {
            QSettings settings(cfg.configFile(), QSettings::IniFormat);
            settings.setValue("Updater/updateAvailable"_L1, installer);
            settings.setValue("Updater/updateTargetVersion"_L1, "1.0.0"_L1);
            settings.setValue("Updater/updateTargetVersionString"_L1, "1.0.0"_L1);
            settings.setValue("Updater/autoUpdateAttempted"_L1, true);
            settings.sync();
        }

        // the update was installed: the running binary is newer than the target
        QVERIFY(Updater::Helper::currentVersionToInt() > Updater::Helper::stringVersionToInt("1.0.0"_L1));

        // what Application::configVersionMigration() does on that very first
        // start, before the updater gets a chance to look at its own state
        cfg.setClientVersionString("1.0.0"_L1);
        cfg.cleanUpdaterConfiguration();

        NSISUpdater updater(QUrl("http://localhost:1/updateinfo.xml"_L1));
        updater.handleStartup();

        QVERIFY(!QFileInfo::exists(installer));
        QVERIFY(!QFileInfo::exists(msiLog));
    }

#ifdef HAVE_QHTTPSERVER
    void testCapPassiveNoticeDoesNotDownload()
    {
#if CAP_GITHUB_UPDATES
        QTemporaryDir tempDir;
        QVERIFY(tempDir.isValid());
        QVERIFY(ConfigFile::setConfDir(tempDir.path()));
        QHttpServer httpServer;
        bool manifestHit = false;
        httpServer.route("/latest", [](QHttpServerResponder &responder) {
            QHttpHeaders headers;
            headers.append(QHttpHeaders::WellKnownHeader::Location, "/manifest.xml"_ba);
            responder.write(""_ba, headers, QHttpServerResponder::StatusCode::Found);
        });
        httpServer.route("/manifest.xml", [&manifestHit](QHttpServerResponder &responder) {
            manifestHit = true;
            QHttpHeaders headers;
            headers.append(QHttpHeaders::WellKnownHeader::ContentType, "application/xml"_ba);
            responder.write(QByteArrayLiteral("<owncloudclient><version>99.0.0.1</version>"
                "<versionstring>Release</versionstring><downloadurl>https://example.invalid/installer.msi</downloadurl>"
                "<web>https://example.invalid/official</web></owncloudclient>"), headers);
        });
        QTcpServer tcpServer;
        QVERIFY(tcpServer.listen(QHostAddress::LocalHost));
        QVERIFY(httpServer.bind(&tcpServer));
        const auto url = QUrl(QStringLiteral("http://127.0.0.1:%1/latest").arg(QString::number(tcpServer.serverPort())));
        QCOMPARE(url.port(), int(tcpServer.serverPort()));
        QVERIFY(Updater::Helper::stringVersionToInt(QStringLiteral("99.0.0.1")) > Updater::Helper::currentVersionToInt());
        PassiveUpdateNotifier updater(url);
        QSignalSpy notice(&updater, &OCUpdater::newUpdateAvailable);
        updater.checkForUpdate();
        QTRY_VERIFY_WITH_TIMEOUT(manifestHit, 10000);
        QTRY_COMPARE_WITH_TIMEOUT(updater.downloadState(), int(OCUpdater::UpdateOnlyAvailableThroughSystem), 10000);
        QCOMPARE(notice.size(), 1);
        QCOMPARE(notice.first().at(2).toUrl(), QUrl(QStringLiteral("https://github.com/capskov/desktop/releases")));
        QVERIFY(!updater.performUpdate());
        QVERIFY(!updater.handleStartup());
        QSettings settings(ConfigFile().configFile(), QSettings::IniFormat);
        QVERIFY(settings.value("Updater/updateAvailable").toString().isEmpty());

        // A redirect away from the authorized origin must fail without a notice.
        QTcpServer unexpectedServer;
        QVERIFY(unexpectedServer.listen(QHostAddress::LocalHost));
        const auto unexpectedPort = unexpectedServer.serverPort();
        httpServer.route("/unexpected", [unexpectedPort](QHttpServerResponder &responder) {
            QHttpHeaders headers;
            headers.append(QHttpHeaders::WellKnownHeader::Location,
                QByteArray("http://127.0.0.1:") + QByteArray::number(unexpectedPort) + "/manifest.xml");
            responder.write(""_ba, headers, QHttpServerResponder::StatusCode::Found);
        });
        PassiveUpdateNotifier rejectingUpdater(QUrl(QStringLiteral("http://127.0.0.1:%1/unexpected").arg(QString::number(tcpServer.serverPort()))));
        QSignalSpy rejectedNotice(&rejectingUpdater, &OCUpdater::newUpdateAvailable);
        rejectingUpdater.checkForUpdate();
        QTRY_COMPARE_WITH_TIMEOUT(rejectingUpdater.downloadState(), int(OCUpdater::DownloadTimedOut), 10000);
        QCOMPARE(rejectedNotice.size(), 0);
        QVERIFY(!unexpectedServer.hasPendingConnections());
#else
        QSKIP("CAP update channel is not enabled");
#endif
    }

    void testUpdaterDownloadRedirect()
    {
        QTemporaryDir tempDir;
        ConfigFile::setConfDir(tempDir.path()); // we don't want to pollute the user's config file
        QVERIFY(tempDir.isValid());
        QDir dir(tempDir.path());

        // set up a download server that provides the version info and redirects the download request to e.g. some object storage
        QHttpServer httpServer;
        httpServer.route("/updateinfo.xml", [](const QHttpServerRequest &request, QHttpServerResponder &responder) -> void {
            auto downloadTarget = request.url();
            downloadTarget.setPath("/Nextcloud.msi");
            qInfo() << "redirecting to" << downloadTarget;

            QHttpHeaders headers;
            headers.append(QHttpHeaders::WellKnownHeader::ContentType, "application/xml"_ba);

            auto xmlResponse = "<?xml version=\"1.0\"?>\n<owncloudclient><version>600.0.0</version><versionstring>Nextcloud Client 600.0.0</versionstring><downloadurl>"_ba;
            xmlResponse.append(downloadTarget.toEncoded());
            xmlResponse.append("</downloadurl><web>https://nextcloud.com/install</web></owncloudclient>"_ba);

            responder.write(xmlResponse, headers);
        });
        httpServer.route("/Nextcloud.msi", [](QHttpServerResponder &responder) -> void {
            QHttpHeaders headers;
            headers.append(QHttpHeaders::WellKnownHeader::Location, "/storage/blob/42?signature=1234abcd&signatureVersion=2026-01-21"_ba);
            responder.write(""_ba, headers, QHttpServerResponder::StatusCode::Found);
        });

        bool redirectHit = false;
        httpServer.route("/storage/blob/42", [&redirectHit](QHttpServerResponder &responder) -> void {
            QHttpHeaders headers;
            headers.append(QHttpHeaders::WellKnownHeader::ContentType, "application/octet-stream"_ba);
            redirectHit = true;

            responder.write("This would be the installer"_ba, headers);
        });

        QTcpServer tcpServer;
        QVERIFY(tcpServer.listen(QHostAddress::LocalHost));
        QVERIFY(httpServer.bind(&tcpServer));
        const QString baseUrl = "http://%1:%2"_L1.arg(tcpServer.serverAddress().toString(), QString::number(tcpServer.serverPort()));
        qInfo() << "Listening on" << baseUrl;

        NSISUpdater updater(QUrl("%1/updateinfo.xml"_L1.arg(baseUrl)));
        QSignalSpy downloadAvailableSpy(&updater, &OCUpdater::newUpdateAvailable);
        updater.checkForUpdate();
        downloadAvailableSpy.wait();
        QCOMPARE(downloadAvailableSpy.size(), 1);
        QVERIFY(redirectHit);

        ConfigFile cfg;
        QSettings settings(cfg.configFile(), QSettings::IniFormat);
        const auto downloadedUpdateFilePath = settings.value("Updater/updateAvailable"_L1).toString(); // anonymous const in ocupdater.cpp
        const auto expectedUpdateFilePath = FileSystem::joinPath(cfg.configPath(), "Nextcloud.msi");
        QCOMPARE(QDir::cleanPath(QDir::fromNativeSeparators(downloadedUpdateFilePath)),
                 QDir::cleanPath(QDir::fromNativeSeparators(expectedUpdateFilePath)));
        QFile updateFile(expectedUpdateFilePath);
        QVERIFY(updateFile.open(QIODevice::ReadOnly));
        const auto updateContents = updateFile.readAll();
        updateFile.close();
        QCOMPARE(updateContents, "This would be the installer"_ba);
    }
#endif
};

QTEST_GUILESS_MAIN(TestUpdater)
#include "testupdater.moc"
