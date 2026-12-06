package org.mybatis.jpetstore.acceptance;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

import java.beans.Introspector;
import java.beans.PropertyDescriptor;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.stream.Collectors;

import javax.sql.DataSource;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.ApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ContextConfiguration;
import org.springframework.test.context.junit.jupiter.SpringExtension;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.servlet.view.InternalResourceViewResolver;
import org.mybatis.jpetstore.domain.Account;
import org.mybatis.jpetstore.domain.Cart;
import org.mybatis.jpetstore.domain.Item;
import org.mybatis.jpetstore.domain.Order;
import org.mybatis.jpetstore.service.CatalogService;
import org.mybatis.jpetstore.web.controllers.AccountController;
import org.mybatis.jpetstore.web.controllers.OrderController;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.web.servlet.MvcResult;

/**
 * petstore-08: a new order gets an order number that contains the order date.
 * <p>
 * The order number is the order's id, or a new order-number property of {@link Order} (any readable property named
 * like orderId, orderNo, orderNum or orderNumber), so that both "change the id" and "add a number column" pass.
 */
@ExtendWith(SpringExtension.class)
@ContextConfiguration(locations = "file:src/main/webapp/WEB-INF/applicationContext.xml")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD)
class DatedOrderNumberAcceptanceTest {

  private static final DateTimeFormatter YYMMDD = DateTimeFormatter.ofPattern("yyMMdd");

  @Autowired
  private ApplicationContext context;

  @Autowired
  private DataSource dataSource;

  private JdbcTemplate jdbc() {
    return new JdbcTemplate(dataSource);
  }

  private MockMvc mvc(Class<?> controllerType) {
    Object controller = context.getAutowireCapableBeanFactory().createBean(controllerType);
    return MockMvcBuilders.standaloneSetup(controller)
        .setViewResolvers(new InternalResourceViewResolver("/WEB-INF/jsp/", ".jsp")).build();
  }

  /** Builds the order the checkout pages put in the session, for the sample account "j2ee". */
  private Order orderFor(Object... itemIdAndQuantity) {
    CatalogService catalogService = context.getBean(CatalogService.class);
    Cart cart = new Cart();
    for (int i = 0; i < itemIdAndQuantity.length; i += 2) {
      String itemId = (String) itemIdAndQuantity[i];
      Item item = catalogService.getItem(itemId);
      cart.addItem(item, true);
      cart.setQuantityByItemId(itemId, (Integer) itemIdAndQuantity[i + 1]);
    }
    Order order = new Order();
    order.initOrder(account(), cart);
    return order;
  }

  private static Account account() {
    Account account = new Account();
    account.setUsername("j2ee");
    account.setFirstName("ABC");
    account.setLastName("XYX");
    account.setAddress1("901 San Antonio Road");
    account.setAddress2("MS UCUP02-206");
    account.setCity("Palo Alto");
    account.setState("CA");
    account.setZip("94303");
    account.setCountry("USA");
    return account;
  }

  /** Submits the final "confirm" step of checkout for the given session order. */
  private MvcResult confirm(Order order) throws Exception {
    MockHttpSession session = new MockHttpSession();
    session.setAttribute("order", order);
    session.setAttribute("accountBean", new AccountController.AccountSession(account(), new ArrayList<>(), true));
    return mvc(OrderController.class).perform(post("/order/new").param("confirmed", "true").session(session))
        .andReturn();
  }

  @Test
  void newOrderNumberContainsTheOrderDate() throws Exception {
    Order order = orderFor("EST-1", 1);

    Order placed = placedOrder(confirm(order), order);

    Set<String> days = orderDays(placed);
    Map<String, String> numbers = orderNumbers(placed);
    List<String> dated = numbers.values().stream()
        .filter(number -> days.stream().anyMatch(day -> number.replaceAll("\\D", "").contains(day)))
        .collect(Collectors.toList());
    assertThat(dated).as("order number properties %s contain the order date as yyMMdd or yyyyMMdd (%s)", numbers, days)
        .isNotEmpty();

    List<String> storedValues = jdbc().queryForList("SELECT * FROM orders").stream()
        .flatMap(row -> row.values().stream()).filter(Objects::nonNull).map(value -> String.valueOf(value).trim())
        .collect(Collectors.toList());
    assertThat(storedValues).as("the dated order number is stored with the order").containsAnyElementsOf(dated);
  }

  @Test
  void ordersPlacedOnTheSameDayGetDifferentNumbers() throws Exception {
    Order first = orderFor("EST-1", 1);
    Order second = orderFor("EST-2", 1);

    Map<String, String> firstNumbers = orderNumbers(placedOrder(confirm(first), first));
    Map<String, String> secondNumbers = orderNumbers(placedOrder(confirm(second), second));

    assertThat(firstNumbers).isNotEmpty();
    for (Map.Entry<String, String> entry : firstNumbers.entrySet()) {
      assertThat(secondNumbers.get(entry.getKey())).as(entry.getKey()).isNotEqualTo(entry.getValue());
    }
    assertThat(jdbc().queryForObject("SELECT COUNT(*) FROM orders", Integer.class)).isEqualTo(2);
  }

  private static Order placedOrder(MvcResult result, Order submitted) {
    Object modelOrder = result.getModelAndView() == null ? null : result.getModelAndView().getModel().get("order");
    return modelOrder instanceof Order ? (Order) modelOrder : submitted;
  }

  private static Map<String, String> orderNumbers(Order order) throws Exception {
    Map<String, String> numbers = new LinkedHashMap<>();
    for (PropertyDescriptor property : Introspector.getBeanInfo(Order.class).getPropertyDescriptors()) {
      if (property.getReadMethod() != null && property.getName().matches("(?i)order_?(id|no|num|number)\\w*")) {
        Object value = property.getReadMethod().invoke(order);
        if (value != null) {
          numbers.put(property.getName(), String.valueOf(value).trim());
        }
      }
    }
    return numbers;
  }

  private static Set<String> orderDays(Order order) {
    Set<String> days = new LinkedHashSet<>();
    days.add(LocalDate.now(ZoneId.systemDefault()).format(YYMMDD));
    days.add(LocalDate.now(ZoneOffset.UTC).format(YYMMDD));
    days.add(LocalDate.now(ZoneId.of("Asia/Seoul")).format(YYMMDD));
    if (order.getOrderDate() != null) {
      days.add(order.getOrderDate().toLocalDate().format(YYMMDD));
    }
    return days;
  }
}
