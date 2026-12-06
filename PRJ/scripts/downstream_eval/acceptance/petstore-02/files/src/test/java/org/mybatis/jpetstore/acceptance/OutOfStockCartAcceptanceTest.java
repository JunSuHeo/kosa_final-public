package org.mybatis.jpetstore.acceptance;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;

import java.beans.Introspector;
import java.beans.PropertyDescriptor;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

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
import org.mybatis.jpetstore.domain.Cart;
import org.mybatis.jpetstore.domain.CartItem;
import org.mybatis.jpetstore.web.controllers.CartController;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.web.servlet.ModelAndView;

/**
 * petstore-02: an item with no stock is not put in the cart, and the user is told why.
 */
@ExtendWith(SpringExtension.class)
@ContextConfiguration(locations = "file:src/main/webapp/WEB-INF/applicationContext.xml")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD)
class OutOfStockCartAcceptanceTest {

  private static final Pattern NOTICE_NAME = Pattern.compile("(?i).*(message|msg|notice|error|warn|alert).*");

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

  @Test
  void outOfStockItemIsNotAddedAndUserIsTold() throws Exception {
    jdbc().update("UPDATE inventory SET qty = 0 WHERE itemid = ?", "EST-1");
    MockHttpSession session = new MockHttpSession();

    MvcResult result = null;
    Exception error = null;
    try {
      result = mvc(CartController.class)
          .perform(get("/cart/addItem").param("workingItemId", "EST-1").session(session)).andReturn();
    } catch (Exception e) {
      error = e;
    }

    assertThat(cartItemIds(session, result)).as("items in cart").doesNotContain("EST-1");
    assertThat(error != null || hasNotice(result, session))
        .as("a notice for the user in the model, flash attributes, session, redirect or an error").isTrue();
  }

  @Test
  void inStockItemIsStillAdded() throws Exception {
    MockHttpSession session = new MockHttpSession();

    MvcResult result = mvc(CartController.class)
        .perform(get("/cart/addItem").param("workingItemId", "EST-2").session(session)).andReturn();

    assertThat(cartItemIds(session, result)).containsExactly("EST-2");
  }

  private static List<String> cartItemIds(MockHttpSession session, MvcResult result) {
    List<String> ids = new ArrayList<>();
    List<Cart> carts = new ArrayList<>();
    if (session.getAttribute("cart") instanceof Cart) {
      carts.add((Cart) session.getAttribute("cart"));
    }
    ModelAndView mav = result == null ? null : result.getModelAndView();
    if (mav != null && mav.getModel().get("cart") instanceof Cart && !carts.contains(mav.getModel().get("cart"))) {
      carts.add((Cart) mav.getModel().get("cart"));
    }
    for (Cart cart : carts) {
      for (CartItem cartItem : cart.getCartItemList()) {
        ids.add(cartItem.getItem().getItemId());
      }
    }
    return ids;
  }

  private static boolean hasNotice(MvcResult result, MockHttpSession session) throws Exception {
    MockHttpServletResponse response = result.getResponse();
    if (response.getStatus() >= 400) {
      return true;
    }
    if (!result.getFlashMap().isEmpty()) {
      return true;
    }
    ModelAndView mav = result.getModelAndView();
    if (mav != null) {
      for (Object value : mav.getModel().values()) {
        if (carriesNotice(value, 0)) {
          return true;
        }
      }
    }
    for (String name : Collections.list(session.getAttributeNames())) {
      if (carriesNotice(session.getAttribute(name), 0)) {
        return true;
      }
    }
    String redirect = response.getRedirectedUrl();
    if (redirect != null && redirect.contains("?")) {
      for (String param : redirect.substring(redirect.indexOf('?') + 1).split("&")) {
        if (NOTICE_NAME.matcher(param.split("=")[0]).matches()) {
          return true;
        }
      }
    }
    return false;
  }

  private static boolean carriesNotice(Object value, int depth) throws Exception {
    if (value == null || depth > 2) {
      return false;
    }
    if (value instanceof CharSequence) {
      return value.toString().trim().length() > 0;
    }
    if (value instanceof Collection) {
      for (Object element : (Collection<?>) value) {
        if (element instanceof CharSequence && carriesNotice(element, depth + 1)) {
          return true;
        }
      }
      return false;
    }
    if (value instanceof Map) {
      for (Object element : ((Map<?, ?>) value).values()) {
        if (element instanceof CharSequence && carriesNotice(element, depth + 1)) {
          return true;
        }
      }
      return false;
    }
    if (value.getClass().getName().startsWith("java.")) {
      return false;
    }
    for (PropertyDescriptor property : Introspector.getBeanInfo(value.getClass(), Object.class)
        .getPropertyDescriptors()) {
      Method getter = property.getReadMethod();
      if (getter != null && getter.getParameterCount() == 0 && NOTICE_NAME.matcher(property.getName()).matches()) {
        Object noticeValue = getter.invoke(value);
        if (noticeValue instanceof CharSequence || noticeValue instanceof Collection) {
          if (carriesNotice(noticeValue, depth + 1)) {
            return true;
          }
        }
      }
    }
    return false;
  }
}
