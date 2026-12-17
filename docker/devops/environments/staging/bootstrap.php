<?php
// WP-CLI runs this once on a fresh isolated database. Never rotate or delete
// keys in an existing shop. Standard output is captured privately by Python.
global $wpdb;
// Creating an application password normally notifies the account owner.
// The disposable site must never try to deliver these notifications.
add_filter('pre_wp_mail', '__return_true');
$admin = get_user_by('login', 'staging_admin');
if (!$admin || DB_NAME !== 'wc_staging' || !class_exists('WooCommerce')) {
    WP_CLI::error('Unexpected Staging site.');
}

// Match the local checkout prerequisites without installing or updating plugins.
WC_Install::create_pages();
update_option('woocommerce_enable_myaccount_registration', 'yes');
update_option('woocommerce_ship_to_destination', 'shipping');
update_option('woocommerce_currency', 'EUR');
update_option('woocommerce_default_country', 'ES');
update_option('woocommerce_cod_settings', ['enabled' => 'yes', 'title' => 'Cash on delivery']);
$zone = new WC_Shipping_Zone();
$zone->set_zone_name('Test Shipping');
$zone->add_location('ES', 'country');
$zone->save();
$instance = $zone->add_shipping_method('flat_rate');
if (!$instance || wc_get_page_id('checkout') <= 0) {
    WP_CLI::error('Staging checkout setup failed.');
}
update_option("woocommerce_flat_rate_{$instance}_settings",
    ['title' => 'Flat rate', 'tax_status' => 'none', 'cost' => '0']);

$key = wc_rand_hash();
$secret = wc_rand_hash();
if (!$wpdb->insert($wpdb->prefix . 'woocommerce_api_keys', [
    'user_id' => $admin->ID,
    'description' => 'Temporary Staging',
    'permissions' => 'read_write',
    'consumer_key' => wc_api_hash($key),
    'consumer_secret' => $secret,
    'truncated_key' => substr($key, -7),
])) {
    WP_CLI::error('Staging key creation failed.');
}
$password = WP_Application_Passwords::create_new_application_password(
    $admin->ID, ['name' => 'Temporary GraphQL validation']
);
if (is_wp_error($password)) {
    WP_CLI::error('Staging application password creation failed.');
}
echo wp_json_encode([
    'WC_KEY' => $key,
    'WC_SECRET' => $secret,
    'WP_ADMIN_APP_PASSWORD' => $password[0],
]);
