// src/components/PrivacyPolicy.tsx
import { ExternalLink } from 'lucide-react'

export default function PrivacyPolicy() {
  return (
    <div className="max-w-3xl mx-auto space-y-8 text-gray-700 text-sm leading-relaxed">

      <h1 className="text-2xl font-bold text-gray-900">Privacy Policy</h1>

      <p>
        The administrators of HSeekerDB provide the following privacy notice to explain what personal data is
        collected, for what purposes, how it is processed and how we keep it secure.
      </p>

      {/* Section 1 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">1. Who controls your personal data and how to contact us?</h3>
        <p>
          All data are collected and processed by the administrators of the HSeekerDB database, operated by
          the Georgakopoulos-Soares Lab at the University of Texas at Austin.
        </p>
      </section>

      {/* Section 2 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">2. What is the lawful basis for data collection?</h3>
        <p>
          Data are collected to help monitor website functionality, resolve issues, improve the allocated
          resources and provide services to you adequately.
        </p>
      </section>

      {/* Section 3 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">3. What personal data is collected from users?</h3>
        <p className="mb-2">The personal data collected by the website's services are as follows:</p>
        <ol className="list-decimal list-inside space-y-1">
          <li>IP address</li>
          <li>Date and time of a visit to the service</li>
          <li>Operating System</li>
          <li>Browser</li>
          <li>Amount of data transmitted</li>
        </ol>
        <p className="mt-3 mb-2">The data administrators use the aforementioned data for the following processes:</p>
        <ol className="list-decimal list-inside space-y-1">
          <li>To provide the user access to the service</li>
          <li>To conduct and monitor data protection activities</li>
          <li>To conduct and monitor website security</li>
          <li>To better understand the needs of the users and guide future improvements of the service</li>
          <li>To communicate with users and answer their questions</li>
        </ol>
      </section>

      {/* Section 4 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">4. Who has access to your personal data?</h3>
        <p>
          Any collected personal data is solely accessed and controlled by the website's administrators
          (see section 1). No other person has access to the data.
        </p>
      </section>

      {/* Section 5 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">5. Will your personal data be transferred to other organisations?</h3>
        <p className="mb-2">
          Any personal data directly collected by HSeekerDB's services are handled by the administrators of
          HSeekerDB exclusively. <strong>There are no transfers to any other organisations whatsoever for
          these data</strong>.
        </p>
        <p>
          Please note that HSeekerDB utilizes a number of third-party resources to provide you with the best
          possible experience. These include{' '}
          <a href="https://react.dev/" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">React</a>,{' '}
          <a href="https://fastapi.tiangolo.com/" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">FastAPI</a>,{' '}
          <a href="https://duckdb.org/" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">DuckDB</a>,{' '}
          <a href="https://recharts.org/" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">Recharts</a>, and{' '}
          <a href="https://tanstack.com/query" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">TanStack Query</a>.{' '}
          Some of these resources may store cookies and record data to function. The administrators of
          HSeekerDB are <strong>not</strong> responsible for the treatment of any data by these services. You
          are advised to consult the Privacy Policies of each service through their respective web pages.
        </p>
      </section>

      {/* Section 6 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">6. How long is your personal data kept?</h3>
        <p>
          Any personal data directly obtained from you will be retained for the minimum amount of time
          possible to ensure legal compliance and to facilitate internal and external audits if they arise.
        </p>
      </section>

      {/* Section 7 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">7. Cookies Policy</h3>
        <p className="mb-2">
          HSeekerDB uses cookies to achieve functionality and provide you with the best possible experience.
          Specifically, we use cookies for the following purposes:
        </p>
        <ol className="list-decimal list-inside space-y-1 mb-3">
          <li>Functionality: we use cookies for the proper functionality of the web services offered by HSeekerDB.</li>
          <li>Security: we use cookies as part of the security measures aimed at protecting your privacy, and our website and services generally.</li>
          <li>Cookie consent: we use cookies to store your preferences in relation to the use of cookies more generally.</li>
        </ol>
        <p className="mb-2">
          Most browsers allow you to refuse to accept cookies and to delete cookies. You can obtain
          up-to-date information about blocking and deleting cookies via these links:
        </p>
        <ol className="list-decimal list-inside space-y-1">
          <li><a href="https://support.google.com/chrome/answer/95647?hl=en" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">Google Chrome</a></li>
          <li><a href="https://support.mozilla.org/en-US/kb/enable-and-disable-cookies-website-preferences" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">Mozilla Firefox</a></li>
          <li><a href="https://help.opera.com/en/latest/web-preferences/" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">Opera</a></li>
          <li><a href="https://support.microsoft.com/en-gb/help/17442/windows-internet-explorer-delete-manage-cookies" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">Microsoft Internet Explorer</a></li>
          <li><a href="https://support.apple.com/guide/safari/manage-cookies-sfri11471/mac" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">Apple Safari</a></li>
          <li><a href="https://privacy.microsoft.com/en-us/windows-10-microsoft-edge-and-privacy" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">Microsoft Edge</a></li>
        </ol>
        <p className="mt-3">Blocking <strong>all</strong> cookies will have a negative impact upon the usability of HSeekerDB.</p>
      </section>

      {/* Section 8 */}
      <section>
        <h3 className="text-base font-semibold text-gray-800 mb-2">8. Your rights regarding personal data</h3>
        <p className="mb-2">You have the right to:</p>
        <ol className="list-decimal list-inside space-y-1 mb-3">
          <li>Not be subject to decisions based solely on automated processing of data without human intervention.</li>
          <li>Request, at reasonable intervals, information about the personal data processed about you.</li>
          <li>Request information to understand data processing activities applied to you.</li>
          <li>Object at any time to the processing of your personal data unless we can demonstrate legitimate reasons.</li>
          <li>Request free rectification or erasure of your personal data if not processed in accordance with data protection policies.</li>
        </ol>
        <p className="mb-2">Rights 4 and 5 above are only available when processing is not necessary to:</p>
        <ol className="list-decimal list-inside space-y-1">
          <li>Comply with a legal obligation.</li>
          <li>Perform a task carried out in the public interest.</li>
          <li>Exercise authority as a data controller.</li>
          <li>Archive for public interest, historical research, or statistical purposes.</li>
          <li>Establish, exercise or defend legal claims.</li>
        </ol>
        <p className="mt-3">
          Any requests and objections can be sent to us via the{' '}
          <a
            href="https://www.georgakopoulos-soares-lab.com/"
            target="_blank"
            rel="noopener noreferrer"
            className="text-indigo-600 hover:underline inline-flex items-center gap-0.5"
          >
            lab website <ExternalLink size={12} />
          </a>.
        </p>
      </section>

      {/* License */}
      <div className="border-t pt-8 space-y-6">
        <h1 className="text-2xl font-bold text-gray-900">License</h1>
        <p>
          We have chosen to apply the{' '}
          <a
            href="http://creativecommons.org/licenses/by-sa/4.0/?ref=chooser-v1"
            target="_blank"
            rel="noopener noreferrer"
            className="text-indigo-600 hover:underline"
          >
            Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)
          </a>{' '}
          license to HSeekerDB.
        </p>

        <div className="flex flex-wrap gap-2 items-center">
          <a
            href="http://creativecommons.org/licenses/by-sa/4.0/?ref=chooser-v1"
            target="_blank"
            rel="license noopener noreferrer"
            className="text-indigo-600 hover:underline font-medium text-sm"
          >
            Attribution-ShareAlike 4.0 International
          </a>
          <img style={{ height: '22px' }} src="https://mirrors.creativecommons.org/presskit/icons/cc.svg?ref=chooser-v1" alt="CC" />
          <img style={{ height: '22px' }} src="https://mirrors.creativecommons.org/presskit/icons/by.svg?ref=chooser-v1" alt="BY" />
          <img style={{ height: '22px' }} src="https://mirrors.creativecommons.org/presskit/icons/sa.svg?ref=chooser-v1" alt="SA" />
        </div>

        <section>
          <h3 className="text-base font-semibold text-gray-800 mb-2">You are free to:</h3>
          <ul className="list-disc list-inside space-y-1">
            <li><strong>Share</strong> — copy and redistribute the material in any medium or format for any purpose, even commercially.</li>
            <li><strong>Adapt</strong> — remix, transform, and build upon the material for any purpose, even commercially.</li>
          </ul>
          <p className="mt-2">The licensor cannot revoke these freedoms as long as you follow the license terms.</p>
        </section>

        <section>
          <h3 className="text-base font-semibold text-gray-800 mb-2">Under the following terms:</h3>
          <ul className="list-disc list-inside space-y-1.5">
            <li><strong>Attribution</strong> — You must give appropriate credit, provide a link to the license, and indicate if changes were made.</li>
            <li><strong>ShareAlike</strong> — If you remix, transform, or build upon the material, you must distribute your contributions under the same license.</li>
            <li><strong>No additional restrictions</strong> — You may not apply legal terms or technological measures that legally restrict others from doing anything the license permits.</li>
          </ul>
        </section>

        <section>
          <h3 className="text-base font-semibold text-gray-800 mb-2">Notices:</h3>
          <p>
            You do not have to comply with the license for elements of the material in the public domain
            or where your use is permitted by an applicable exception or limitation. No warranties are given.
          </p>
        </section>

        <div className="border-t pt-6">
          <h2 className="text-lg font-bold text-gray-800 mb-3">Disclaimer</h2>
          <p className="mb-2">Please note that the authors and maintainers of HSeekerDB:</p>
          <ul className="list-disc list-inside space-y-2">
            <li>make no warranties regarding the correctness of the data, and disclaim liability for damages resulting from its use.</li>
            <li>cannot provide unrestricted permission regarding the use of the data, as some data may be covered by patents or other rights.</li>
            <li>provide the HSeekerDB service for research and informational purposes only. It is not in any way intended to be used as a substitute for professional medical advice, diagnosis, treatment or care.</li>
          </ul>
        </div>
      </div>
    </div>
  )
}
