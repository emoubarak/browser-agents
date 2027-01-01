// Sends the "set it up for me" requests by email. Only the site can call it (service binding MAIL): it has no public address.
// Needs: the send_email binding EMAIL, and the secret TO, an address verified in the Cloudflare account.
export default {
  async fetch(request, env) {
    const { subject, text, replyTo } = await request.json();
    try {
      await env.EMAIL.send({ to: env.TO, from: { email: "setup@browsie.dev", name: "Browsie" }, replyTo, subject, text });
      return new Response(null, { status: 204 });
    } catch (e) {
      console.error("mail refused", e.code);
      return new Response(null, { status: 502 });
    }
  },
};
